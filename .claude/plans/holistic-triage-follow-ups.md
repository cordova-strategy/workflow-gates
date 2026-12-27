# Follow-ups to the holistic-triage and narrow-verdict change (#1794)

## Context

Goal: close the five follow-up items #1794 left open in its "Known limits", so that the disposition rules, the architect's challenge text and the design record state each fact once and agree, without adding new rules, stops or findings of their own.

Ask: "if I can have fewer questions to me with no drop in quality/decision making that's a net improvement." (carried from a handoff) "But the devil is in the details. The naive approach of stopping or limiting findings on new wording is incorrect. I think the correct approach is getting it right the first or second time at most." (carried from a handoff) "I want to stop having to restate those rules myself to every agent I work with in every session. It's incredibly wasteful." (carried from a handoff) "Ok 1794 is merged so let's work on the follow ups"

Why now: #1794 merged with ten non-invariant findings and two audit items logged as fixes for a later PR, and two enforcement-invariant keeps whose record line was deferred. The ledger rows for them are live decisions on `holistic-triage-narrow-stop-logging` and appear in #1794's body.

The five follow-ups, in the orchestrator's words from #1794's "Known limits" (not the engineer's wording):

1. `docs/design-decisions/code-review-fix-strategy-and-narrow-verdict.md` restates rules that `claude-skills/skills/code-review/SKILL.md` and `claude/.claude/agents/plan-architect.md` state. The architect's advice was one sweep of the whole record under the rule in `.claude/rules/design-decisions.md` "Cite, don't restate", keeping only the reasons: the departure from #1582, the heavier-mechanism skip, and the why-sections.
2. Two docstrings in `claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py`, on `test_agent_mode_section_matches_pin` and `test_agent_mode_section_carries_phrase`, omit why the phrase params exist. The region tripwire's docstring already states it.
3. The `MODE=challenge` section of `plan-architect.md` does not tell the architect to work out its own fix for an ADDRESS row before it reads the dispatched fix.
4. The project-layer sentence in `code-review/SKILL.md` (the `**Project-layer scope:**` paragraph) lost the half saying a layer may add output fields in its own section.
5. The design record's Known gaps has no line for an invariant finding the orchestrator first tags DEFER, whose same-block ADDRESS partner then stays narrowable. The engineer kept it as a known gap in #1794.

Settled in #1794 and not reopened here: the Fix strategy paragraph stays prose, the Step 0.6 lead-in, plan row 33 of the earlier plan, the concession-test sentences, and the earlier plan's text on the private read. Items that only restate wording in those blocks are out.

Constraints carried from #1794: `code-review/SKILL.md` was trimmed to at most `main`'s size at the engineer's request, and `plan-architect.md` is 301 lines against a 300-line mark. A follow-up that adds text to either file pairs it with a cut that fails the behavior test, so neither grows.

Series: this is the only PR still to merge for the disposition-routing redesign after #1794. PR 4, the plan-size threshold, was reviewed and dropped.

## Approach

Land all five follow-ups in one PR, mostly as deletions, without growing `code-review/SKILL.md` or `plan-architect.md`. Each edit is checked against named sibling sentences before it lands, and every deletion from the design record is mapped, before dispatch, to a quoted line that still states it.

Alternatives set aside:

- dropping follow-up 3 or 4 (row 1)
- putting the own-fix rule in the critique lead (row 2)
- paying for its line by rewrapping (row 4)
- paying for the project-layer clause at another block (row 5)
- leaving the new clause without a phrase param (row 21)
- a third dispatch (row 15)
- rewording each record sentence that leans on the landed-fix check (row 22)

**Root:** #1794 left five gaps between the code-review disposition rules, the architect's challenge text, their tests and their design record. The record restates rules and lacks one known gap, two docstrings omit why the phrase params exist, the challenge lets the architect read a dispatched fix before forming its own, and the project-layer sentence lost a permission. Close all five so that neither instruction file grows and each edit holds up in its first or second review round.

**Givens:**

- G1. `check-skill-length.sh` denies a commit that grows a gated `SKILL.md` past both its base length and its 19,000-character cap, and `code-review/SKILL.md` is far over the cap, so any growth is denied. Reason: changing the cap is the decision `docs/design-decisions/skill-character-cap-for-compaction-reinjection.md` owns, outside this plan. [verified: `claude/.claude/hooks/check-skill-length.sh:136-145`, `claude/.claude/hooks/_lib.sh:3298-3303`, `wc -c` gives 102,126 bytes]

**Rows:**

1. All five follow-ups land. Dropping 3 or 4 would cancel part of the Ask line's "let's work on the follow ups", and each passes `agent-review`'s behavior test (`claude-skills/skills/agent-review/SKILL.md:74`). Without 3 the architect can anchor on the fix it critiques (round-23 agent-review item 3). Without 4 a project layer that adds an output field meets "they do not override the output format" with no permission for the field (round-23 skill-review item 3). [verified: `agent-reviews/skill-and-agent-audit-1798261764-holistic-triage-narr.md` in the `holistic-triage-narrow-stop-logging` worktree; `git show 90925e4f` shows the cut sentence] anchors: root

2. Follow-up 3 appends a parallel clause to the own-answer sentence at `plan-architect.md:267`, leaving its existing words byte-identical. The clause does not go in the critique lead at :272, where the audit suggested it. Round 20 listed the critique rules so that the lead stacks none (old ledger row "plan-architect.md critique paragraph stacks narrow, revise and edit-bound rules as sentences"). :267 is where the section already puts the agent's own answer first. The agent follows this text, and the challenge-section pin and row 21's param fix it, so it is written out:
   > Work out each row's disposition yourself before you read its rationale, and each ADDRESS row's fix before you read the fix the prompt carries.

   "The fix the prompt carries" names the dispatched fix in the section's own terms (:254-255, "The prompt carries ... each ADDRESS row with the fix it will dispatch"), so the clause never uses "fix" for both the agent's fix and the dispatched one. Paragraph :267-270 reflows from four lines to five at the file's 79-column wrap. [verified: `plan-architect.md:254-283`; the old branch's review-history file; textwrap probe of the new paragraph at width 79] anchors: row1

3. The new clause gets no phrase param. No rule in its paragraph (:267-270) has one, and the whole-section pin fails on any edit there. A finding asking for one is coverage-only. [verified: `test_code_review_challenge_and_round_cap.py:468-559`] anchors: row2 — superseded by row21: the whole row; the clause gets a phrase param

4. `plan-architect.md:102-103`, one sentence, is cut to pay for row 2's line, taking the file from 301 lines to 300. It fails the behavior test: :97-100 already sends the agent to `plan-it/SKILL.md` "for the exact section grammar", whose Step 5 holds the heading literals (`plan-it/SKILL.md:159`), and :115-116 already cites Step 5 for the placeholder. `docs/design-decisions/plan-architect-writes-its-own-plan-sections.md:41` ("cites Step 5 for the placeholder and names only the headings its edit rules need") stays true, and no test reads the sentence. Lighter options fail:
   - No clause in the challenge section saves a whole line: dropping the reason after "End with no `Stance:` line" leaves that paragraph at five lines.
   - A greedy rewrap of :293-295 saves one line but splits the `strategy: revise` code span across two lines.
   - The audit's other candidates change behavior: :237-238 is a size-limit escape hatch and :297 is the flip argument's bar.

   [verified: `plan-architect.md:97-116`; `plan-it/SKILL.md:159`; `git grep` finds no test reading the sentence; textwrap probes at width 79] anchors: row2

5. Follow-up 4 rewrites `code-review/SKILL.md:244` whole. The `/code-review` session follows it, so it is written out:
   > **Project-layer scope:** the Spawn decisions format is base-skill-only. Project-layer skills (loaded at Step 0.5) extend checklists and may add output fields in a new section they own, never overriding the output format.

   It restores the fact #1794 cut ("A project layer that wants to add fields should do so via an additive section, not by replacing the base format."). "A new section they own" names where the fields go: a section the layer adds, not a sixth per-finding field (:246-252) or a tag on the **Spawn decisions:** line. Three cuts pay for the clause inside the paragraph, each stated elsewhere:
   - "mandatory": :235, "Follow with a mandatory **Spawn decisions:** line".
   - "`code-review-*/SKILL.md`, ": :31, Step 0.5's glob.
   - "compose by extending": the new text's "extend checklists".

   The sentence goes from 223 characters to 220, so G1's gate passes and no second block changes. Keeping "mandatory" as well would make it 230. It keeps "output format", the section heading's term, over the earlier consult's "base format". It stays unpinned, as it was before #1794 cut it, because a pin would add coverage the diff did not remove. [verified: `code-review/SKILL.md:31,235,244,246-252`; character-count probe; `git grep` finds no test or eval reading the sentence] anchors: row1

6. Follow-up 2. `test_agent_mode_section_carries_phrase`'s docstring states the fact its two sibling tripwire docstrings state (:704-705, :793-794): each param names one rule, so a change that rewrites the whole-section pin and drops that rule still fails here. Its present "claims presence only" sentence goes, because the class docstring (:221-225) states it. `test_agent_mode_section_matches_pin`'s docstring drops its second sentence, matching its sibling pin docstrings (:240-241, :251), so the reason lives once, beside the params. That sentence's "not a reworded one" was also wrong: rewording a pinned phrase fails its param. [verified: test file :220-225, :239-251, :294-296, :561-562, :703-705, :792-794] anchors: root

7. The record sweep classifies each sentence or clause of `docs/design-decisions/code-review-fix-strategy-and-narrow-verdict.md` once, under `.claude/rules/design-decisions.md` "Cite, don't restate":
   - It states what the **Fix strategy.** paragraph, the disposition-challenge region or the agent's `MODE=challenge` section requires: delete it. Record :5 already names those three as canonical, so a deletion needs no new citation.
   - It states why, as an engineer quote, a precedent or departure, a reason, a cost, a gap, a rollback or an alternative: keep it byte-identical.
   - Mixed: delete only the rule clause, rewording no more than grammar needs.

   Known gaps, Cost, Rollback and Alternatives stay whole except the edits rows 11 and 22 make, because each states a gap, a cost or a rejected option, and rounds 9 and 10 tightened Known gaps to the skill's wording. Critical files fixes every edit, so `code-writer` classifies nothing. [verified: `.claude/rules/design-decisions.md`; old review-history rows sourced at record :95-125] anchors: root

8. The sweep keeps these sentences although each touches a rule:
   - :9's first sentence, the decision the record exists for.
   - :23's first sentence, because `test_region_outcome_tokens_presence_in_record` (test file :434-466) requires `` `fix-architect` `` and `` `fix-orchestrator` `` in this record.
   - :54, because the region never says a `fix-architect` row is not SETTLED, and its "so" clause is the reason.
   - :58-59, the invariant that Known gaps :95 calls "this record's invariant", and its reason.
   - :61-62, each a reference plus its reason; round 18 corrected :62's reason.
   - :68, which round 20 kept as a cost of making the coordinated fix the unit when it cut the other cost beside it.

   [verified: record; test file :434-466; `git show 15439a1e` record lines 66-68; old review-history row "Design record lines 68, 117, 124 repeat lines 66, 92, 89"] anchors: row7

9. Record :39 restates the landed-fix check nearly word for word (`code-review/SKILL.md:279`, "it confirms the fix landed as the finding required"). It keeps the check's name and its role as the second time the Ask's quote allows, and cites `code-review/SKILL.md` § "Ripple effect triage" for what the check does, in the short citation form :40 uses. The restated duty's "each earlier fix", which the check scopes to rows the same agent raised, goes with it (row 22). Round 18 deleted only :39's second sentence, so this continues that fix rather than undoing it. [verified: `code-review/SKILL.md:256,279`; old review-history row "Record line 40 second sentence and line 108 repeat facts"] anchors: row7

10. Critical files D2's deletion map pairs each record deletion with the file, line and quoted text that still states it, in `agent-review` checklist item 14's shape (`agent-review/SKILL.md:159-165`). A quote may come from the skill, the agent or the record itself. The map is fixed before dispatch, so `/plan-review` of this plan is its second reader before any commit, and `code-writer` confirms each pair rather than choosing it. `code-writer` returns Y or N per pair, and an N restores its clause. The session then checks that each quote is in its file after whitespace collapse (Verification step 7), and a miss restores its clause. Those checks show presence, not equivalence. Equivalence rests on the plan's reviewers and on `/code-review` of the diff. The map goes into the PR body. [verified: `agent-review/SKILL.md:159-167`; each quote found at the line the map cites, by a whitespace-collapsing probe] anchors: row7

11. Follow-up 5 adds a third case under the Known gaps bullet at record :89, carrying these facts:
    - The case: the orchestrator first tags DEFER a finding the enforcement-invariant rule bars, and an ADDRESS row sits at the same block.
    - Why it stays open: barring reaches a row only through a coordinated fix (`code-review/SKILL.md:422`). The DEFER row has no fix when the barring runs, so it sits in no coordinated fix unless another row's fix closes its finding. The shared block alone bars nothing. The ADDRESS row stays numbered, and a conceded narrow or revision can change its fix without the barred finding in view.
    - The parent's framing holds for it: the concession tests run before the barred row has a fix (`code-review/SKILL.md:427`, :430), so only the next round's landed-fix check can catch it, within the reach row 22's bullet states.

    Two consequential edits keep the record's other claims true. :89's count of cases goes from two to three. :85's claim that every fix in a coordinated fix holding a barred finding is the orchestrator's alone is limited to the rows in that fix when the barring runs, since this case is the exception. [verified: `code-review/SKILL.md:355,422,427,430`; record :85, :89-91] anchors: root

12. The gap is recorded, not closed, because the Context says the engineer kept it as a known gap in #1794. [unverified: the readable review-history file ends at round 22 and holds no round-23 row] anchors: row11 — superseded by row19: its provenance; the keep now rests on the engineer's selected label

13. Sibling check. Before returning, `code-writer` reads each sibling that Critical files names for an edit and reports, per sibling, "agrees" or the phrase that conflicts. A conflict inside the edit's own block is fixed there. A conflict anywhere else stops the dispatch and is reported, not fixed. An edit's siblings are:
    - the rest of its block;
    - each sentence in the four files that states the same fact or uses the same term, found with `grep` on the edit's key terms;
    - each test pin, param or docstring that quotes the block;
    - each earlier fix at that block in the old branch's review history, which the edit must not undo.

    This applies the Ask's "getting it right the first or second time" before review instead of after it. [verified: plan Ask line; `agent-reviews/review-history-1798261764-holistic-triage-narr.md` in the `holistic-triage-narrow-stop-logging` worktree] anchors: root

14. Each `code-writer` prompt names this plan file and its dispatch's Critical files entry instead of restating them, which serves the Ask's quote about not restating rules to every agent. [verified: plan Ask line] anchors: root

15. Two `code-writer` dispatches run in sequence: D1 edits the instruction text and its test, then D2 edits the record. The file sets are disjoint, and D2 runs second so its row-10 quotes match the final text. A separate dispatch for `code-review/SKILL.md` would restate D1's review-gate context for one sentence. [verified: `plan-it/SKILL.md:118-134`] anchors: root

16. The record's Cost section is not edited for row 2. Its bullet "The architect reviews every numbered ADDRESS row's fix" still holds, and the existing own-disposition rule has no cost line of its own. [verified: record :78] anchors: row2

17. No edit lands on what the Context lists as settled in #1794: `code-review/SKILL.md:33-52` (Step 0.6), :355 (the **Fix strategy.** paragraph), :427 (the concession tests) and the earlier plan. [verified: Critical files below] anchors: root

18. The three goal quotes carried on the Ask line still describe what the engineer wants from this PR. [engineer-verified: "All three still stand (Recommended)"] anchors: root

19. The DEFER-first gap is recorded, not closed, because the engineer kept it as a known gap. The quote is the label they selected at a stop in PR #1794's review, not in this `/plan-review`. That stop asked whether to keep two invariant findings as known gaps: that round's CISO R1, which is this case, and its R2, the plan-revision case. The tag covers only the keep, which leaves the gap open. Writing the line into the record is follow-up 5, which the orchestrator proposed. [engineer-verified: "Keep both as known gaps (Recommended)"] anchors: row11

20. The Known-gaps line settles no re-raise. `code-review/SKILL.md:414` asks an invariant keep again on every re-raise and never carries it, so a reviewer who raises the DEFER-first gap in this PR's review gets a fresh stop-and-ask, not a DEFER. [verified: `code-review/SKILL.md:414`] anchors: row19

21. Row 2's sentence gets one phrase param in `test_agent_mode_section_carries_phrase` (test file :468-559). Its phrase is the whole sentence, so it guards both clauses, and its invariant says the agent forms its own disposition and fix before reading the dispatched ones. Without it, an edit that drops the clause and rewrites the pin in one commit passes every test, the gap row 6's docstring names. In #1794's review, rounds 4, 5, 7, 8, 12 and 16 ADDRESSed a rule in these sections that lacked a param. The DEFERs of rounds 5, 9 and 13 rested on another layer already guarding the rule, and no other layer guards this one. [verified: `agent-reviews/review-history-1798261764-holistic-triage-narr.md` lines 17, 24, 25, 31, 32, 37, 38, 41, 46, 50 and 63 in the `holistic-triage-narrow-stop-logging` worktree; test file :468-562; `git grep` finds the sentence only at `plan-architect.md:267` and the pin] anchors: row2

22. The record gains a first Known gaps bullet, citing `code-review/SKILL.md` § "Ripple effect triage" on one line. It states the reach of the landed-fix check that record :84, :88, :89, row 11's new case and Alternatives :111 rely on:
    - The check binds only the reviewer that raised a row, and only when that reviewer is spawned again (`code-review/SKILL.md:279`, "each earlier ADDRESS row the same agent raised").
    - A row no reviewer agent raised, such as one in Lane `orchestrator` (:353), has no reviewer bound to check it. Another reviewer raises a missing fix only when it sees one.
    - A gap the record says that check catches therefore stays open when neither holds.

    One bullet qualifies all five claims, where rewording each would state the same condition five times. It states the gap and cites the check, under "Cite, don't restate". [verified: `code-review/SKILL.md:279,351,353`; record :84, :88, :89, :111] anchors: row11

## Critical files

**D1, instruction text and test** (Verification steps 2-6 and 9):

- `claude/.claude/agents/plan-architect.md`
  - :267-270: row 2's clause, paragraph rewrapped at 79 columns.
  - :102-103: delete (row 4).
  - Siblings of :267:
    - :198, the Review stance's own-answer sentence; :254-255; the pin and params in the test file.
    - Left byte-identical: the critique list :272-283 and the argument sentence :297-300.
    - Earlier fixes at :254-283 left untouched: round 20's instruction-first order and listed rules, and round 21's restored "named" trigger and "or".
  - Siblings of :102-103:
    - :97-101; :115-116; `plan-it/SKILL.md:65,159`; `docs/design-decisions/plan-architect-writes-its-own-plan-sections.md:41`.
    - Tests that read the section around the sentence: `test_plan_pipeline_skills.py` :383-405, :689-700 and the `_SECTION_PHRASE_PINS` entries at :819-860.
- `claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py`
  - `_PINNED_PLAN_ARCHITECT_CHALLENGE_SECTION` (:192-193) gains row 2's clause.
  - `test_agent_mode_section_carries_phrase`'s list (:468-559) gains row 21's param.
  - Docstrings at :295-296 and :562, per row 6. Reuse: the fact the docstrings at :704-705 and :793-794 state.
  - Siblings: :220-225, :239-251, :703-705, :792-794. The round-22 DEFER at :541-547 stays as it is.
- `claude-skills/skills/code-review/SKILL.md`
  - :244: row 5's text.
  - Siblings: :31, :55, :235, :242, :246-252, :398, and the sentence in `.claude/rules/skill-and-agent-self-review.md` calling the project-layer glob "for *additive* refinements".

**D2, design record** (Verification steps 2, 7 and 8):

- `docs/design-decisions/code-review-fix-strategy-and-narrow-verdict.md`, by current line number. Every line not listed stays byte-identical.
  - :11: delete the colon and the list after "never authors a disposition".
  - :17: delete the sentence starting "A simpler solution is therefore".
  - :19: delete the list after "what no single narrow can", which names two of the agent's three revise conditions.
  - :23: delete the sentence starting "Each replaces `upheld`".
  - :39: row 9.
  - :44: delete "Their new paths reach only existing stops:", since the first sentence already says the design adds no stop.
  - :46-51: delete.
  - :52: delete its first sentence. The second, the heavier-mechanism skip, stays as a paragraph and names the heavier-mechanism consult, because its antecedent goes.
  - :60: delete.
  - :61: with :60 gone, name the test-required copy as a further exception to :58's invariant, beside the site :58 already excepts, in place of "is the stated exception".
  - A new first bullet under the Known gaps heading, before :84: row 22.
  - :85, :89 and a new third sub-bullet under :89: row 11.
  - Siblings: `code-review/SKILL.md:279`, :355 and :419-439; `plan-architect.md` § "MODE=challenge"; record :5, the canonical pointer every deletion leans on; :25-27, whose "They" keeps :23's first sentence as its antecedent; :58; :84, :88 and :111, which row 22's bullet qualifies; :95; :97-99, which still cite the sentence starting "A row's edits land"; the earlier record fixes in the old review history (rounds 9, 10, 16, 18 and 20), none undone.

Deletion map (row 10), by current line number. D1 moves agent lines past :270 up one, and D2 moves record lines, so each check searches the whole file.

| Removed | Still stated |
|---|---|
| :11 list | `code-review/SKILL.md:426` "concede, applying the flip, only when you then reach its result"; :422 "A barred row is not challenged"; :427 "Otherwise its rows keep their fixes, with no stop"; :428 "Such an ADDRESS row stays ADDRESS" |
| :17 sentence | `code-review/SKILL.md:355` "prefer rewriting or deleting what the finding names, or reusing a shape the file already uses, to adding text or a mechanism"; `plan-architect.md:275-276` "Narrow a row only when you can name a simpler fix that closes its finding, which may be another row's"; record :52 "A fix the architect makes lighter" |
| :19 list | `plan-architect.md:277-278` "Revise the strategy only when the fixes, taken together, go wrong in a way no narrow names"; :279 "findings that share a cause get no coordinated fix"; :280 "two fixes contradict each other" |
| :23 sentence | `code-review/SKILL.md:432` "`fix-architect`, in place of `upheld`, on a row with a `<n>. narrow` verdict or a row a revision names, when it took the architect's fix"; :433 "`fix-orchestrator`, in place of `upheld`, on such a row that kept its own fix" |
| :44 clause | record :44 "add no stop rule, rule id, Stop records bullet or `--architect-matched` stop" |
| :46 | `code-review/SKILL.md:355` "becomes a finding of its own, which the contradiction route matches like any other" |
| :47 | `code-review/SKILL.md:355` "waits for any consult or stop that takes that row" and "it takes the stop-and-ask the rule that bars it prescribes"; record :44 "add no stop rule" |
| :48 | `code-review/SKILL.md:426` "Concede an ADDRESS row's flip only when every other finding of its coordinated fix still closes without that row's edits" and "Otherwise an ADDRESS row stays ADDRESS" |
| :49 | `code-review/SKILL.md:430` "matching the contradiction route to that fix and to each row it adds" |
| :50 | `code-review/SKILL.md:427` "Otherwise its rows keep their fixes, with no stop" |
| :51 | `code-review/SKILL.md:427` "A narrow on a DEFER row is no verdict"; :428 "such DEFER rows are one blocking stop-and-ask" |
| :52 first sentence | `code-review/SKILL.md:430` "Apply the heavier-mechanism rule to each row now ADDRESS and to each fix taken from the architect"; :372 "A disagreement between the orchestrator and the returned recommendation is a blocking stop-and-ask to the human" |
| :60 | `code-review/SKILL.md:355` "A row's fix edits only its own block" and "becomes a finding of its own, which the contradiction route matches like any other" |

Projected diff: about 55 changed lines.

## Verification

1. Run `mktemp -d` once and write its printed path literally as `<scratch>` in the commands below.
2. After each dispatch, `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py > <scratch>/select-tests-<n>.log 2>&1`, with a new file name each run, exits 0. It runs the challenge test file, `test_agent_roster.py` and `test_review_dispatch_contracts.py` (the `plan-architect.md` entry in `TEST_OVERRIDES`, `_named_tests.py:90`), and the two repository-wide checks. Its log names `code-review/SKILL.md` and the record as left to CI, because a `.md` path with no override selects no test. Tests that read the edited files but are not selected, such as `test_plan_pipeline_skills.py`, `test_skill_citation_grammar.py`, `test_design_decision_files.py`, `test_code_review_disposition_rules.py` and `test_review_orchestrator_and_review_pr.py`, run only in CI's `tests` check. The run is not widened by hand (`CLAUDE.md` § "Commands").
3. `scripts/venv-run.sh ruff check claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py > <scratch>/ruff.log 2>&1` exits 0.
4. `wc -l claude/.claude/agents/plan-architect.md` prints 300.
5. Row 2's sentence is in the agent file, compared after whitespace collapse because it wraps: `python3 -I -c 'import sys; t=" ".join(open(sys.argv[1]).read().split()); sys.exit(sys.argv[2] not in t)' claude/.claude/agents/plan-architect.md "Work out each row's disposition yourself before you read its rationale, and each ADDRESS row's fix before you read the fix the prompt carries."` exits 0. Step 2's pin test and row 21's param check that the test file carries the same text.
6. `code-review/SKILL.md` does not grow. The commit gate in G1 is the check, and row 5 expects −3 characters.
7. For each row of Critical files D2's deletion map, step 5's program, run with that row's file and quote, exits 0, and a miss restores the clause. ``grep -n -F '`code-review/SKILL.md` § "Ripple effect triage"' docs/design-decisions/code-review-fix-strategy-and-narrow-verdict.md`` prints a line for each of the citations rows 9 and 22 add, because `test_skill_citation_grammar.py` needs each on one line and runs only in CI. `grep -n '^## Ripple effect triage$' claude-skills/skills/code-review/SKILL.md` prints the heading they cite.
8. `code-writer`'s sibling report (row 13) marks every sibling "agrees".
9. Before the commit, per `.claude/rules/skill-and-agent-self-review.md`, run `skill-management:skill-review` on the `code-review/SKILL.md` diff (hook-enforced) and `agent-review` on the `plan-architect.md` diff. Rows 4 and 5 give their checklist item 14 audits the surviving line for each cut. No fixture pair re-runs: no eval cell exercises `MODE=challenge` (`evals/fixtures/plan-architect-cells/cells.json` has none), and no eval reads the project-layer sentence.
10. `/code-review`, then `/ready-for-review`, as the shipping rules require.

## Out of scope

- A CHANGELOG entry. #1794's entry sits under `[Unreleased]` (`CHANGELOG.md:5`, :158), row 5 restores text the last release already carried, and row 2 refines the challenge that entry announces.
- The round-23 audit items outside the five follow-ups: agent-review items 2, 4, 5 and 6, and skill-review items 1, 2, 4, 5 and 6. Agent-review item 1, the length past 300 lines, closes as a side effect of row 4.
- What the Context lists as settled in #1794 (row 17).
- A wider pass over Known gaps, Cost, Rollback and Alternatives for restated rules (row 7).
- A pin or param for row 5's project-layer sentence (row 5).
- Other design records that may restate the skill, such as `docs/design-decisions/architect-disposition-challenge-standing-rule.md`. The follow-up names one record.
- The after-return-arm design (record :95) and the `/review-pr` simplest-fix question (earlier plan :942), which #1794 names as follow-ups outside these five.
- A plan-architect cells run for row 4. The self-review rule's re-run covers rewording near a fixture-verified clause, the cells are review-findings revision cases that do not target that sentence, and the runner refuses while the installed charter differs from `HEAD` (`evals/README.md:785-788`).
- Rewrapping other `plan-architect.md` paragraphs to save lines, which would be cosmetic churn outside the follow-ups.
