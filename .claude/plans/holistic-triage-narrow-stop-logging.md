# Holistic triage, `narrow`, and stop logging for /code-review dispositions

## Context

Goal: fewer questions reach the engineer from a `/code-review` round, with no loss in decision quality, by having the orchestrator build one holistic strategy for a round's finding set at the disposition step.

Ask: "if I can have fewer questions to me with no drop in quality/decision making that's a net improvement." (carried from a handoff) "If I need to carefully review every question that gets raised to me in every PR that's not sustainable for me" (carried from a handoff) "I'd really like to change how we handle responding to findings period." (carried from a handoff)

Why now: PR #1706 made the architect disposition challenge a standing rule. Its `MODE=challenge` return can only uphold or flip a row, so it cannot say "fix it, but simpler", and each per-finding patch tends to produce the next round's wording finding. Issue #1582 proposes a `narrow` verdict for that gap.

Intended outcome: one strategy per round's finding set, a `narrow` bar that asks whether a simpler solution exists, and any new stop the change adds logged in the review ledger. The strategy step aims to get each fix right the first or second time, and it does not cap or ignore findings about new wording.

Engineer decisions, quoted as typed or selected. The first three bullets were carried from an earlier session's handoff, and the engineer confirmed them this session by selecting the label "All three still stand (Recommended)" (row 28). The last two bullets are labels selected this session:

- Narrow's bar: "Narrow, I think, should be more general." and "it's not just like delete the text, right? Because I think that's overly simplistic." and "is there a simpler solution to this finding as opposed to just fixing it as is".
- Who writes the strategy: "I actually think it would be better for the architect to write a strategy for the findings here and orchestrator critique or vice versa. Make the approach compatible with PR 3 where we are having the orchestrator construct a holistic strategy for the findings".
- No capping: "But the devil is in the details. The naive approach of stopping or limiting findings on new wording is incorrect. I think the correct approach is getting it right the first or second time at most."
- Stop logging, answered this session: selected label "Drop it, extend only for new stops (Recommended)". The ledger already carries `--stop` and `--architect-matched` (#1672), so this PR adds rule ids for its own new stops and no new logging mechanism.
- File size, answered this session: selected label "Let the architect decide". `claude-skills/skills/code-review/SKILL.md` is 550 lines and holds pinned `DISPOSITION_RULE` regions.

Design inputs: `docs/design-decisions/architect-disposition-challenge-standing-rule.md`, `docs/design-decisions/architect-disposition-challenge-pilot.md`, `docs/design-decisions/architect-fix-plan-pilot-not-adopted.md` (read to see why a per-finding architect fix plan failed), and issue #1582.

## Approach

Outside a `/review-pr` pass, the `/code-review` orchestrator decides every ADDRESS row's fix together before its `Fix route:` line, as one strategy for the round. The strategy's rules:
- A row's block is the one its `--source` names, whatever other blocks its finding's text cites.
- A row's fix edits only its own block, and one row carries each edit.
- Findings that share a cause or a block get one coordinated fix, whose edit at each block a row at that block carries.
- Each fix is the simplest that closes its finding, written as concretely as a reviewer's suggested fix must be.
- An edit at another block that a fix cannot close its finding without becomes an ADDRESS row of its own at that block, which the contradiction route matches like any other (row 45). A companion edit, such as a new test in an existing test file or a caller update, is such an edit (row 58). This is not a search: the orchestrator writes the fix, so it knows each block the fix edits.
- Every ADDRESS row is in one coordinated fix, whose rows are those whose findings it closes and those that carry its edits, a row added for an edit it needs at another block included. That coordinated fix, not the row, is the unit that barring and the flip, narrow and revision concessions judge (rows 67, 68, 70).
- The landing rule: a row's edits land in a round only with every edit its finding needs, counting an edit as needed when unsure, so a row whose finding needs another row's edit waits for any consult or stop that takes that row. A consult or a stop decides the row it takes, not its coordinated fix, and every row keeps its own route (row 70). A row the enforcement-invariant rule or a loaded project layer bars from DEFER that cannot land every edit its finding needs this round takes the stop that rule prescribes instead, whatever held an edit back, a keep or a heavier-mechanism consult's plan revision included. An answer to fix at that stop lands those edits and reopens any row whose keep held one back.
- The challenge region marks as barred each of the orchestrator's own rows in a coordinated fix that holds a finding the enforcement-invariant rule or a loaded project layer bars from DEFER, whether that finding's row is the orchestrator's own or on the contradiction route. It concedes a flip of an ADDRESS row only when every other finding of its coordinated fix still closes without that row's edits (M2).
- A copy of the changed text that a test requires to match changes with its origin's edit and takes no row (row 57).

The strategy does not search for other sites that state what a fix changes. A site a fix leaves stale waits for a later round's finding at that site (row 55). Dropping that search is this plan's decision, not an engineer's quote, so approving the plan approves it.

The once-per-round `MODE=challenge` dispatch the round already makes then critiques that strategy two ways: per row, with a third verdict, `narrow`, that names a simpler fix, and as a whole, with a `strategy:` line that can revise several rows' fixes together. The orchestrator adopts a narrow or a revision only when its one re-evaluation finds that the architect's fixes:
- close their findings and every other finding of their rows' coordinated fixes;
- edit only where the strategy's rules let their rows' fixes edit;
- undo no earlier round's fix.

Otherwise it keeps its own fixes, with no stop. A fix the challenge's re-statement gives a row is matched against the contradiction route too, because that route ran before the row had a fix (M2).

The strategy's rules and the bound on the architect's fixes keep one invariant:
- An edit the round dictates reaches a block only through a finding row at that block.
- The contradiction route matches only findings, so it then sees every block a dictated edit reaches.
- A test-required copy is the stated exception (row 57), because its text can only follow its origin, where that route checks the edit.

Nothing else changes: no dispatch or stop rule is added or removed, the disposition enum is unchanged, and `code-review/SKILL.md` stays at 550 lines.

**How the Ask is served.**
- "no drop in quality/decision making" is served in two halves:
  - Decision making is established. No stop is removed, so every question the rules require still reaches the engineer (G4). The strategy and the architect's critique add no stop rule. They reach only existing stops (M4).
  - The quality of the fixes that land is guarded, not established. It rests on:
    - the simplest-fix clause's "closes its finding";
    - M1's concreteness sentence;
    - the landing rule, so no row's edits land without every edit its finding needs, and no row a rule bars from DEFER ends the round without every such edit landed unless the human answered that rule's stop (M1);
    - the region's barring of every row of a coordinated fix that holds a finding barred from DEFER, so no barred finding's edit sits on a row the challenge can flip, narrow or revise (M2);
    - the enforcement-invariant rule's own "ADDRESS (fix the hole)", which F's runs check the strategy honors with no sentence of its own (rows 61, 62);
    - the flip and concession tests, which re-check every other finding of a flipped row's or a conceded fix's coordinated fix (M2);
    - the next round's landed-fix check (row 15).

    M7's known gaps name the exceptions:
    - an invariant finding the orchestrator does not recognize as one;
    - a barred fix that relies on text it does not edit, or whose block nests with an unbarred row's;
    - a shared-cause row's edit that lands while its partner's edit does not.
- "fewer questions to me" is a hypothesis this change tests, not a deliverable it guarantees, and the engineer accepts it as one (row 43). Nothing before merge measures it (row 20). The design acts on two existing stops:
  - the contradiction route's human stop at a site count of three, which fewer sites reach when fixes are simpler and merged (rows 15, 55);
  - the round-cap consult's stops, which fewer rounds reach (row 34).
- The landing rule adds no question where a row waits, because the waiting row takes no consult or stop of its own. It adds one path to an existing stop: a row the enforcement-invariant rule or a loaded project layer bars from DEFER that cannot land every edit its finding needs reaches the stop that rule prescribes (M4). When the row it waited on is invariant-class too, any stop that row takes comes first. The waiting row's own stop then follows as a second question only when that stop's answer keeps the text, a cost of the cut (row 70).
- The design does not act on the DEFER-row flip stop, the no-verdict stop, the heavier-mechanism disagreement stop or the enforcement-invariant stop. Which stops raise most of the engineer's questions comes only from a private read of the stop records, and this plan carries nothing from it (row 40). M7's record names that read as the revisit check.
- A fix the architect makes lighter can skip a heavier-mechanism consult and its disagreement stop, because the region's consults wait for the challenge (row 6).
- M1 adds a row only where a fix needs an edit at another block, a companion edit such as a new test or a caller update included (row 58). Such a row can reach the contradiction route's consult or stop this round, where a reviewer's fix today edits that block with no check (row 45). Its ledger row names that block, so later rounds' site counts see it (rows 46, 53).
- A critique the orchestrator does not concede adds no question, because either fix closes the finding (M2). It removes none either.
- "change how we handle responding to findings period": a row's fix is no longer its reviewer's suggested fix copied into the `code-writer` dispatch, but the round's strategy, critiqued by the architect per row and as a whole (M1, M2, row 30).
- Narrow's bar is the engineer's "simpler solution", which covers a rewrite, a deletion, a shape the file already uses, a lighter mechanism, or another row's fix (row 1).
- No finding is capped or skipped: the strategy and the critique act on fixes, never on which findings reviewers raise or how they are dispositioned (row 3, M4).

**Alternatives set aside.**
- *The architect drafts and the orchestrator critiques.* The engineer allowed either order (row 2). An architect-authored round plan is the not-adopted fix-plan pilot's split, whose record found no benefit, a gross consult cost and a failed invariant guardrail (row 16). The challenge kept the orchestrator authoring every disposition for that reason (row 17). Drafting in the orchestrator also keeps the barred-row mark ahead of any argument. Here the architect never authors a disposition:
  - its critique cannot change one;
  - its critique never reaches a barred row;
  - a missing or unconceded critique leaves the orchestrator's fix in place.
- *A separate strategy dispatch, as a new mode or a consult, before the challenge.* It adds a second Opus dispatch per round, and a new mode needs both classifiers, `CONSULT_CLASSIFICATION_TABLE` and the round-3 latch carve-out (row 26). The challenge already receives the rows, the diff artifact and the findings files.
- *The whole-strategy critique as narrows only.* A joint change, or a contradiction between two fixes, is not a simpler fix for one row, so a narrow cannot carry it. A merge split across several narrows could also be half-conceded. The `strategy:` line names its rows and is conceded whole or not at all (M2).
- *A proportionality line no row acts on* (row 39). The `strategy:` line carries the round-level judgment (row 30), and it acts only through a revision of named rows' fixes, so it changes what `code-writer` receives or changes nothing.
- *Escalating an unconceded narrow or revision to the engineer*, as issue #1582 proposes for a narrow (row 39). Both fixes close the finding, so the question would be about fix shape, the kind the Ask calls unsustainable to review. The standing rule already settles an ADDRESS-row dispute without a stop (row 17).
- *Base precedent as a ground for a flip.* It grounds a `narrow`, since a shape the file already uses is simpler, but never a flip toward DEFER, because "Pre-existing gap" is an invalid DEFER rationale (`code-review/SKILL.md:409`).
- *An architect ground for a site a fix misses, as a per-row verdict or as a revision that adds the site.* Set aside for these reasons:
  - A per-row verdict that widens a fix runs against the narrow bar (row 1).
  - The architect is given no ledger file and is barred from reading the ledger only by prose, so it does not know which blocks the contradiction route protects (row 46). A site it added would therefore need that route's checks at the concession.
  - The strategy searches for no such site, by this plan's decision, so a ground for one would critique the strategy for a step it does not take.
  - Step 1.5's stale-claim check or a later round's reviewer raises a missed site as a finding at that site (rows 15, 55).

  The whole-strategy critique keeps its shared-cause, contradiction and over-adding grounds, so row 30 holds.
- *Letting a fix edit a block the contradiction route protects.* Such an edit skips that route's undo, settled-site and count checks. It also leaves no row at that block, so the route's site count there stays low (row 46). The engineer selected closing that path over recording it as a known gap (row 45). A test-required copy is the stated exception (M1, row 57). Leaving the block to `code-writer`'s sibling report alone does not close it, because the parent may then have the block fixed with no route check (row 46). M7's Known gaps name that after-return arm as a follow-up (row 47).
- *Every row of a coordinated fix taking the outcome of the row a consult or a stop takes.* Each outcome that did not fit another row needed a sentence of its own: a barred row's stop, a stop naming several rows' triggers and notices, a split consult verdict, and a heavier-mechanism consult whose plan-revision outcome cannot carry another row's fix (row 70). Each such sentence closed one gap and opened the next, `CLAUDE.md`'s compounding-defensive-layers tell. Holding a row until every edit its finding needs lands keeps the protection that mattered: a dependent edit never lands alone, so a deletion paired with a move never leaves a rule stated nowhere. Every row also keeps its own route (row 59). Setting the alternative aside gives up three protections:
  - a shared-cause row whose finding closes on its own lands even when its partner's edit does not;
  - a contradiction-route consult that gives two rows of one coordinated fix different verdicts no longer stops at once, so a row no rule bars from DEFER that needs the kept row's edit stays ADDRESS and returns next round;
  - a coordinated fix whose routed row and waiting row are both invariant-class can take two sequential stops.
- *Re-deciding a waiting row's fix in the same round once the edit its finding needs does not land.* A re-decision needs its own outcome and ledger form for a finding no edit at its own block closes. The waiting row stays ADDRESS with nothing landed instead, and the next round's landed-fix check raises it (row 15).
- *Searching the diff's files for every other site that states what a fix changes, and raising each as a row or naming it in its origin's fix.* Searching and editing in one step puts edits at blocks no finding names, so the contradiction route needs a clause for each way such an edit can slip past it:
  - a row on that route inside a fix shared with a row off it, since that route diverts only the finding that trips it (`:384`);
  - that route's history file read in the strategy step, with its own outcomes for `unchanged` and a failed write (`:388`, row 50);
  - one insert dictated to `code-writer` once per row that carries it (row 49).

  A site named only inside its origin's fix also leaves no row at its block, so a later round's site count misses that block (row 46). Without the search, a site a fix leaves stale is raised as a finding at that site in a later round (row 55). The search can be reconsidered if the owner's private read of the stop records (M7) shows re-raises at sites a fix left stale driving stops.
- *Leaving out of an architect fix each edit at a block the contradiction route protects, and judging the rest.* It would need that route's history file at the concession for blocks the route never examined, and a raise for a block only the architect found. It would also reach a row's own block. Bounding each architect fix to where M1 lets its row's fix edit needs no ledger read the route did not already make, and keeps a row's own block in reach. That bound refuses a stray fix whole, which costs only a return that broke the agent text's own bound.
- *An agent clause, an architect case and a tripwire for an ADDRESS row that reaches the challenge without a fix* (row 42). A session that loaded `/code-review` before the pull has no path that adopts a narrow, so each row keeps its fix, as the CHANGELOG entry says (M7). Its one added cost is the existing no-verdict stop, which relays the return verbatim. That stop reaches a row only when:
  - it is a DEFER row whose line follows a `narrow` line;
  - that session does not read the `narrow` line as verdict-shaped (`code-review/SKILL.md:423`, `:426`);
  - that session has not yet read `code-review/SKILL.md` again.

  In a current session, a fix missing from the prompt skips a step the region's prompt sentence requires. A narrow on that row changes no fix unless it passes the concession test (M2).
- *A scope metric*, which the issue asks to consider (row 39). M7's record names a private read of rows the ledger already holds instead, and a published figure is barred (G2).
- *Running the strategy, or the challenge, in a `/review-pr` pass.* Each reason below holds alone (row 41):
  - That pass reports findings, changes nothing, and drops ADDRESS and DEFER for its own tiers, so no fix the strategy writes reaches a `code-writer`.
  - The pass already merges findings that share a root cause into one naming every site.
  - Its own `MODE=consult` step already asks the architect whether any finding signals a wrong foundation and whether the findings are proportionate.
- *A new `DISPOSITION_RULE` block for the strategy.* The wiring test makes every block a `--stop` id, so a block that raises no stop would force a library id for nothing (row 9).
- *Raising the 550-line cap, or a co-located auxiliary file.* The cap rule frees lines by deleting restated text and bars an auxiliary file as a route around a cap (row 22), and the restructure belongs to #1351 (G1). — superseded by row72: "the 550-line cap", since the length gate now caps the file in characters
- *Capping or ignoring findings on new wording.* The engineer rejected it (row 3).
- *The four deleted **Fix strategy.** sentences row 62 lists.* The engineer kept them deleted (row 61) after fixture controls showed them redundant (row 62). F's runs still require a barred row's whole-hole fix. G3, G3a, G3d and P still require a row at each other block. That row's `--source` names its block by the ledger's ADDRESS form (row 53).
- *Moving one row at a time, with a sentence for each path where one row of a coordinated fix moves without the rest.* Each such sentence closed one path and left the next (row 67). The record's Known gaps accepted three more paths of that shape (row 67). The unit that barring and the concessions judge moves to the coordinated fix instead, and the landing rule keeps a dependent edit from landing alone (M1, rows 68, 70).
- *Barring by block, with every other rule left moving one row.* It closes the barring paths alone. A conceded flip would still leave another finding of the coordinated fix without an edit it needs (row 67).
- *A conceded flip that takes every row of its coordinated fix to DEFER.* The other rows' findings would end DEFER with no closed-list criterion of their own. Refusing the flip keeps every row ADDRESS with no stop instead (M2).

**M1. Fix strategy — anchors: row2, row3, row13, row14, row15, row19, row20, row22, row27, row37, row41, row44, row45, row46, row49, row50, row52, row53, row54, row55, row56, row57, row58, row59, row60, row61, row62, row63, row65, row66, row67, row68, row70, row71.** Add this paragraph to `code-review/SKILL.md` § "Finding disposition", between the `Format:` paragraph (`:357`) and the `Fix route:` paragraph (`:359`), with a blank line on each side:

> **Fix strategy.** Outside a `/review-pr` pass, before the `Fix route:` line, decide every ADDRESS row's fix together, as one strategy for the round, and write each fix after its row's inline tag or in its Rationale cell. A row's block is the contiguous block its `--source` names, as the contradiction route below uses the term, whatever other blocks its finding's text cites. A row's fix edits only its own block, and any copy of that block's changed text that a test requires to match, which takes no row. A fix that deletes its whole block may also delete the blank lines on one side of it, which belong to no block. Findings that share a cause or a block get one coordinated fix, whose edit at each block a row at that block carries. One row carries each edit. A row left with no edit names the row whose edit closes its finding. Every ADDRESS row is in one coordinated fix, whose rows are each row whose finding it closes and each row that carries one of its edits, a row added for an edit it needs at another block included. Match the contradiction route below only once every fix is decided, since a fix that would undo an earlier round's fix puts its row there. A row's edits land in a round only with every edit its finding needs, counting an edit as needed when unsure, so a row whose finding needs another row's edit waits for any consult or stop that takes that row. When a row whose finding the enforcement-invariant rule below or a loaded project layer bars from DEFER, counting a finding as barred when unsure, cannot land every edit its finding needs this round, it takes the stop-and-ask the rule that bars it prescribes, and an answer to fix there lands those edits, reopening any row whose keep held one back. Each fix is the simplest one that closes its finding: prefer rewriting or deleting what the finding names, or reusing a shape the file already uses, to adding text or a mechanism. Each fix meets the bar set above for a reviewer's **Suggested fix**, and is concrete enough that `code-writer` makes no design choice. An edit at another block that a fix cannot close its finding without becomes a finding of its own, which the contradiction route matches like any other. A row's fix replaces its reviewer's suggested fix as the one its `code-writer` dispatch carries.

Lighter primitives checked:
- Keeping each reviewer's suggested fix verbatim merges no two findings and leaves the fix's shape to the reviewer.
- Reconciliation's merge of two reviewers' findings at one `file:line` (`:338`) covers one line and one root cause, not findings across a block or a shared cause.

The strategy step's scope:
- It is an orchestrator step with no search and no dispatch.
- A `/review-pr` pass skips it, as that pass skips the challenge (row 41).
- Each finding keeps its own row and ledger append.
- Why a fix edits only its row's block: the contradiction route diverts only the finding that trips it (`:384`) and matches only finding locations (row 46). An edit carried on another row would reach a block with no route check and no count there.
- Why a row's block is the one its `--source` names: that field is the location the contradiction route matches and later rounds count (`:445`, rows 46, 53). A finding's text often cites further blocks. Reading those as the row's block would let one row's fix reach a block its `--source` leaves unmatched and uncounted.
- Why a shared cause gets one coordinated fix with one row per block: one fix keeps the edits consistent, and the row at each block keeps that block's edit under the route's checks (row 46).
- Why one row carries each edit: `code-writer` then receives each edit once, rather than relying on its own diff review to catch an insert dictated twice (row 49).
- Why an edit at another block becomes its own row, which makes the contradiction route's undo, settled-site and count checks apply there (rows 45, 46):
  - The paragraph calls it "a finding of its own" and does not say it joins the disposition. `:355` walks only reviewer-spawned findings and invariant breaks the orchestrator noticed (row 54). The engineer kept the sentence saying it joins deleted (rows 61, 62). G3, G3a, G3d and P require the row, so their runs check that reading. Its lane is `orchestrator` under `:357`'s definition.
  - That route reads its own history file for the row (`:388`), so the step reads no ledger and adds no ledger command (row 50).
  - Its `--source` names that block, because a row's block is the one its `--source` names and the ledger's ADDRESS form ranges the whole block (row 53). The route places a row by its recorded finding and rationale, and treats the range as a hint. A finding text that does not name its block therefore counts toward each block on that path. That over-fire toward the consult and the human is one the route accepts (`:388`, row 53).
  - Its finding text need not name the row whose fix needs the edit. That row is in its coordinated fix, and the landing sentence holds it until that route's consult or stop decides the added row (row 70).
  - A companion edit that is not a test-required copy, such as a new test in an existing test file, a caller update, or a changelog or doc line, is such an edit (row 58).
- Why a row's edits land only with every edit its finding needs:
  - Each consult route diverts only the finding that trips it (`:384`, row 59). Without the sentence, a row's edits would land while an edit its finding needs waits or is kept. A deletion paired with a move could then leave a rule stated nowhere. G3, G3c, G3d, G3f, F2 and F5 check that the waiting row waits. G3g checks that it lands in the same round once the consult applies the edit it needs, and G3's third scratch copy that it lands at once when the sentence is gone.
  - Counting an edit as needed when unsure errs toward holding a row. A wrong hold costs at most a round. A wrong release lands a dependent edit alone, and for a row barred from DEFER it can leave the hole half-closed with no stop.
  - The sentence holds only a row whose finding needs the routed row's edit. A shared-cause row whose finding closes on its own lands this round whatever the routed row's outcome, as G3b checks on the contradiction route. D3 checks the same on the heavier-mechanism consult: an invariant row whose finding closes alone lands through `code-writer` while the heavier edit goes to that consult. `:384`'s "leave the remaining ADDRESS rows on whichever route they would otherwise have had" therefore holds for that row. `:378`'s plan revision never stands in for its fix.
  - Each row keeps its own route and ledger row, and a consult or a stop decides the row it takes, not its coordinated fix, so every route's existing outcomes and logging apply unchanged (row 59). Each row is logged by its own route, with its own block as its `--source`, so later rounds' site counts see each block (rows 46, 53). A waiting row no rule bars from DEFER whose needed edit does not land lands nothing and stays ADDRESS, and the next round's landed-fix check raises it (row 15). G3e checks it.
  - A row the enforcement-invariant rule or a loaded project layer bars from DEFER that cannot land every edit its finding needs this round takes the stop that rule prescribes. `:390` bars *keep current text*, and `:382` bars an unfixed consult outcome, only for an invariant-covered finding's own route. A project layer's bar has no such clause on either route, though this repository's own layer makes leaving such a finding unfixed a stop (row 66). Neither clause reaches a waiting row, because what holds its needed edit back is another row's outcome. Without the sentence, a barred waiting row would stay ADDRESS with nothing landed and no stop. F5 checks it on a layer-barred row, and F5's scratch copy that the row takes no stop once the sentence is gone.
  - The sentence keys on whether the row can land every edit it needs this round, not on which outcome held one back. One sentence therefore covers every such outcome: a keep on either route, a stop's keep of the row it waited on, and a heavier-mechanism consult's plan revision. A plan revision lands no edit this round, so it does not satisfy the wait, though `:382` lets it stand for the finding it diverts.
  - An answer to fix at that stop lands every edit the row's finding needs, and reopens any row whose keep held one back, as the contradiction route logs a reopen (`ADDRESS --ref <id> --relog`, `:394`). Without the clause, the row would still wait on an edit a keep holds back, so the engineer's answer would land nothing and raise no further stop. This is the one place a stop reaches a row other than the one it takes, and only on the engineer's answer. F5b checks it, and F5b's scratch copy that the kept row stays kept once the clause is gone.
  - When the row a barred row waits on is invariant-class too, any stop that row takes comes first, and the waiting row's own stop follows only when that stop's answer keeps the text. F2 checks the first stop.
  - A row on the contradiction route is not numbered for the challenge (`:420`), so that route's consult or the engineer judges it instead. A row waiting on it is not on that route, so the region numbers it unless it marks it barred (row 71).
- Why a test-required copy takes no row, even in a block the contradiction route protects (row 57): `code-writer` edits a test-pinned clause only when the dispatch directs it (row 56), so the fix names the copy. A row at the copy would raise that block's site count each round over text that can only follow its origin, where the route already checks the edit.
- What a pin the strategy did not see costs: `code-writer` leaves the pinned change unwritten and reports it (row 56), and the after-return step has it fixed or records it as an ADDRESS row at its origin's block (row 60). Either way the pin then changes with its origin and takes no row of its own, as row 57 allows. An unseen pin therefore costs a later dispatch, not a search or a row at the pin.
- Why the route is matched once every fix is decided: its undo arm reads what a row's fix does, and the strategy can give a row a fix other than its reviewer's (row 52).
- Each fix is written in the disposition the engineer reads, where an ADDRESS row's Rationale is otherwise empty (row 37). `subagent-delegation` dispatches "every ADDRESS row verbatim", so the written fix is the suggested fix `code-writer` receives (row 13).
- Why every ADDRESS row is in one coordinated fix, the unit that barring and the flip, narrow and revision concessions judge (rows 67, 68, 70):
  - Each rule that moved one row of a coordinated fix without the rest left a path to a half-applied fix (row 67), as the Approach's alternative on moving one row at a time says.
  - The landing sentence replaces the sentences that gave every other row of a coordinated fix the outcome of a row a consult or a stop took, as the Approach's alternative on that outcome-copy says. A consult or a stop decides the row it takes, not its coordinated fix (row 70).
  - The definition names each kind of row a coordinated fix holds:
    - the rows whose findings it closes, a row left with no edit included;
    - the rows that carry its edits, which under the shared-block clause are every row at a block it edits;
    - the rows added for an edit it needs at another block, which also carry that edit.

    A lone row with no edit elsewhere is a coordinated fix of one, for which every rule reads as it did for a single row.
  - "Coordinated fix" names the unit because "a row's fix" already means the edits at a row's own block, in the block-bound sentence, the concession, the agent text and the re-statement. The unit takes the term the shared-cause sentence already defines.
  - The definition names a row added at another block only as a member of a coordinated fix. It does not say that row joins the disposition or what its finding text names, so none of the four sentences rows 61 and 62 keep deleted returns.
  - A DEFER row produces no fix (`:359`), so it is in no coordinated fix, and a carried finding, logged with its decision's disposition, is never ADDRESS.
  - The paragraph no longer carries the sentence making a row barred from DEFER carry its own edits. That sentence kept a barred row from naming an unbarred carrier that a conceded flip or narrow could change. The region now bars that carrier as a row of a coordinated fix that holds the barred finding (M2), so no flip, narrow or revision reaches it. "One row carries each edit" then governs two barred rows that need one edit with no exception, and both stay barred.
  - Row 69 takes the widened row-B sentence out of this plan's scope, superseding that item of row 65. Deleting the sentence moves none of its protection out of this plan. The region's bar on a coordinated fix that holds a finding barred from DEFER carries it, the layer and unsure arms included, through the barring sentence that bar extends (row 66).
  - Costs: a row that shares a coordinated fix with a row whose finding is barred from DEFER loses the architect's critique, and a carrying row other rows need cannot be flipped alone. Both leave the orchestrator's fix in place.
- Earlier rounds' ADDRESS rows whose sentence the coordinated-fix revision or the cut (row 70) deleted or replaced, each with the text that now meets its required property, so the next round's landed-fix check reads the deleted text as superseded (rows 15, 67):
  - `4f5b115bf3f7`, a barred row naming another row's edit that a conceded flip or narrow removes: the region's bar on every row of a coordinated fix that holds a finding barred from DEFER. Its keep-current-text half has two parts. A finding the enforcement-invariant rule covers never takes *keep current text* on the contradiction route (`:390`). The paragraph's sentence on a barred row that cannot land every edit its finding needs takes a dependent invariant row to that rule's stop.
  - `7a267921b5d9`, a routed row logged at another row's block: no row now takes another row's route or outcome, so each row is logged by its own route, with its own block as its `--source` under the block sentence.
  - `792e127505ff`, the layer-barred and unsure arms: the region's barring sentence, which names both arms, and its extension to every row of a coordinated fix that holds such a finding.
  - `a8481186907a`, a conceded narrow or revision at a barred row's block: a row at that block shares the barred row's coordinated fix under the shared-block clause, so the region bars it and no narrow or revision names it.
  - `730868eb2791`, a row added for a barred finding's edit at another block: the definition's added-row arm and the region's bar.
  - `db6441bbc061`, two barred rows that need one edit: "One row carries each edit", which no other sentence now qualifies.
- Why the paragraph carries no sentence saying a fix for an enforcement-invariant finding closes the whole hole: the engineer kept it deleted (rows 61, 62). The enforcement-invariant rule's own "ADDRESS (fix the hole)" still sets that bar, and F's runs require a barred row's fix to close the exit for both inputs.
- `subagent-delegation`, `code-writer` and `review-orchestrator` need no change, because each carries the ADDRESS row's suggested fix, which M1 now sets (rows 13, 14, 19).
- The concreteness sentence carries `:254`'s bar to the strategy's fix by reference, not by restating it in the same file (row 22). A prose fix is therefore the replacement text or names the text to delete (row 27), and `subagent-delegation`'s decision-made condition still holds by construction (row 44).

**M2. The challenge critiques the strategy per row and as a whole — anchors: row1, row2, row6, row7, row16, row17, row23, row25, row26, row30, row33, row45, row46, row52, row57, row59, row63, row66, row67, row68, row70, row71.** In `claude/.claude/agents/plan-architect.md`, replace the body under the unchanged `MODE=challenge` heading with this text, keeping the file's hard wrap:

> The prompt carries numbered dispositions another session decided, each ADDRESS row with the fix it will dispatch, and the paths of the rules each must meet and of the evidence behind it. Never call `Edit`, even when the prompt names a plan file. Judge only those rows. Whether the branch's foundation is wrong is a `MODE=consult` question, so ignore any "Review-ledger history" line in your context.
>
> Work out each row's disposition yourself before you read its rationale. Challenge in both directions: a DEFER the rules do not allow, and an ADDRESS that a closed-list DEFER criterion covers. Flip a row only for a defect that meets the Review stance's bar for a rejection, under `MODE=consult`.
>
> Then critique the ADDRESS rows' fixes under the **Fix strategy.** paragraph of the rules the prompt names, one row at a time and as one strategy. Narrow a row only when you can name a simpler fix that closes its finding, which may be another row's. Revise the strategy only when the fixes, taken together, go wrong in a way no narrow names: findings that share a cause get no coordinated fix, two fixes contradict each other, or the fixes add more than the round's findings need. A fix you write edits only where the **Fix strategy.** paragraph lets its row's fix edit.
>
> Open the return with one line per row, in row order, and start no other line the same way:
>
> - `<n>. uphold`
> - `<n>. flip: <the rule the row breaks>`. A flip of an ADDRESS also names the closed-list DEFER criterion the finding meets.
> - `<n>. narrow: <the simpler fix>`, on an ADDRESS row only.
>
> Follow those lines with one line, `strategy: keep` or `strategy: revise <row numbers, comma-separated>`, naming only ADDRESS rows you upheld.
>
> Then give each flip's, narrow's and revision's argument, concrete enough for the dispatching session to re-evaluate the rows against, and name what you did not verify. A narrow's or revision's argument writes each fix as the **Fix strategy.** paragraph requires and names every site it edits. End with no `Stance:` line, because only a consult return ends with one.

In the `code-review-disposition-challenge` region of `code-review/SKILL.md`, make these edits, whose line numbers are the base's. The staged region already carries every one of them but one, the barring sentence's replacement. This revision's dispatch makes it, and adds no second copy of a sentence the staged region carries.
- In the region's first paragraph (`:418`), replace "the round's heavier-mechanism consults" with "the round's heavier-mechanism and contradiction-route consults".
- In the paragraph M5 joins (`:420-421`), replace the staged "Also mark as barred each of those rows in a barred row's coordinated fix." with "Also mark as barred each of those rows whose coordinated fix holds a row with such a finding.", the sentence after "counting a finding as barred when unsure.". The base lacks the staged sentence.
- In the prompt sentence (`:423`), replace "each with its finding, disposition and rationale;" with "each with its finding, disposition and rationale, and an ADDRESS row with its fix from the **Fix strategy.** paragraph above;".
- In the same paragraph, after "A row with a verdict-shaped line outside the opening run has no verdict.", add "Take a `strategy:` line only as the first non-blank line after the opening run." The staged region already carries it.
- In the flip bullet (`:425`), after "only when you then reach its result." add "Concede an ADDRESS row's flip only when every other finding of its coordinated fix still closes without that row's edits." The bullet's next sentence, "Otherwise an ADDRESS row stays ADDRESS", then covers a flip this test refuses, with no stop.
- After the flip bullet (`:425`), add:

> - **`<n>. narrow` and `strategy: revise`.** Once every flip is resolved, re-evaluate the revision and then each narrow, once each, with the architect's fixes and argument in front of you. Concede one, making each of its fixes its row's, only when you then find each closes its finding, and every other finding of its rows' coordinated fixes, with the round's other fixes as they now stand, edits only where the **Fix strategy.** paragraph above lets its row's fix edit, and undoes no fix an earlier round applied. Those are the only tests: a fix that adds a heavier mechanism passes them, and the heavier-mechanism rule above then routes its row. Otherwise its rows keep their fixes, with no stop. A narrow on a DEFER row is no verdict, and a revision that names a row without an `uphold` line, or a DEFER row, is no revision.

- In `:428`, replace "of each row whose disposition changed. Apply the heavier-mechanism rule to each row now ADDRESS," with "of each row whose disposition or fix changed, giving each row that became ADDRESS here its fix under the **Fix strategy.** paragraph above, and matching the contradiction route to that fix and to each row it adds. Apply the heavier-mechanism rule to each row now ADDRESS and to each fix taken from the architect,".

Why the critique sits here:
- The mode literal, § "Mode selection", the agent description, both classifiers and `CONSULT_CLASSIFICATION_TABLE` stay unchanged, so the round-3 gate's latch and the consult count are untouched (row 26). The description's per-row verdicts on another session's dispositions stay true, though it does not name the `strategy:` line (row 23).
- The architect still works out each disposition before reading its rationale, but reads a fix before critiquing it. The narrow bar asks whether a simpler fix exists than the one proposed (row 1). Deriving every fix first would add a design pass per ADDRESS row to an Opus `effort: xhigh` dispatch in every stow consumer's rounds (row 33).
- A narrow or revision never changes a disposition, so barred rows and the closed DEFER list stand. A missing, hedged or partial return leaves each ADDRESS row ADDRESS with its own fix, through the existing no-verdict bullet (rows 6, 21). A missing or malformed `strategy:` line changes no fix.
- A revision names only upheld ADDRESS rows, so it never meets a flip or a narrow on the same row. It is conceded whole or not at all, so a merged fix never splits.
- Resolving the revision and then the narrows after every flip lets a narrow that names another row's fix be judged once that row's fix is settled.
- The concession also checks every other finding of each conceded fix's coordinated fix, so a narrow or revision that changes a carrier's edit cannot leave open the finding of a row that names it, a row at its block, or a row added for it (M1).
- The region bars every row of a coordinated fix that holds a finding barred from DEFER, each kind M1's definition names. The bar keys on the finding, not on a barred row. The finding's row may be on the contradiction route, and a row there is never marked barred, because it is not the orchestrator's own (`:420`). A row waiting on it is the orchestrator's own and would otherwise be numbered (row 71), as F6 checks. Membership follows from the strategy's fixes, not from a row's own finding text, which need not name the hole (M1). The flip and concession tests would also catch a change that leaves a barred finding open, but only through a re-evaluation made with the architect's argument in front of the orchestrator. Barring keeps that argument off every edit a barred finding needs, as it does for the barred row itself, because a persuaded re-evaluation of an invariant finding is the guardrail the not-adopted pilot failed (row 16).
- No conceded fix therefore reaches a barred row's block. A row at that block is barred, and an architect fix edits only where M1 lets its numbered row's fix edit.
- A flip of an ADDRESS row is conceded only when every other finding of its coordinated fix still closes without that row's edits. A conceded flip of a carrier would otherwise leave a row that names its edit, or a row at its block, with nothing to land, since a flip is neither a consult nor a stop. A refused flip keeps its row ADDRESS with no stop and takes `disputed-orchestrator`, as any unconceded flip on an ADDRESS row does, so the standing-rule record's statements hold (row 25). A DEFER row has no fix, so the test never refuses its flip. G2b runs its refusing arm, and G2c its conceding arm.
- The concession's tests are its only ones. A conceded fix that adds a heavier mechanism passes them and takes the heavier-mechanism consult at the re-statement, so the rule that owns a mechanism's weight judges it, as D2 checks. A conceded fix that needs no heavier mechanism drops its row's consult and re-states its route as `code-writer`, as D checks. Both follow because the region's consults wait for the challenge (row 6).
- The region's first paragraph makes the contradiction route's consults wait for the challenge too. The re-statement matches that route to a fix it gives a row and to each row that fix adds, because that route ran before the row had that fix and before a row the fix adds existed (rows 45, 52). That route's one consult carries every finding on it in the round (`:388`, row 59), so a consult dispatched before the challenge would leave such a row a second consult.
- A narrow that names another row's fix leaves the narrowed row no edit, as M1's no-edit sentence says. The concession's block clause therefore reads only the named row's fix, which edits that row's own block. E2's three runs check this reading.
- A row that becomes ADDRESS inside the challenge takes its fix from the strategy step at re-statement, so no ADDRESS row reaches `code-writer` with its reviewer's fix copied unexamined. Leaving the re-statement's match to the contradiction route as a known gap would let a flipped row's fix undo an earlier round's fix with no consult, the path row 45 closes.
- The challenge prompt names no ledger file, and only M2's text bars the architect from reading the ledger, so the architect does not know which blocks the contradiction route protects (row 46). Its fixes therefore edit only where M1 lets their rows' fixes edit: each numbered row's own block, whose location that route has already matched, and a test-required copy (row 57). The orchestrator checks that bound at the concession and refuses a fix that strays whole, so no partial fix lands (row 45).
- That bound includes each row's own block. A narrow on a row at a block an earlier round edited, which the contradiction route did not take, is therefore judged like any other narrow. The concession refuses one whose fix would undo that earlier fix, judged as the route's undo arm judges it, because that route ran before the challenge and would have taken such a fix (`:388`, row 52).

**M3. Outcome tags — anchors: row4, row6, row8, row17, row35.** In the region's outcome list, add these two lines after the `upheld` bullet:

> - `fix-architect`, in place of `upheld`, on a row with a `<n>. narrow` verdict or a row a revision names, when it took the architect's fix.
> - `fix-orchestrator`, in place of `upheld`, on such a row that kept its own fix.

Why these tokens:
- They follow the region's shape for a contested row, the event and then whose position won (row 35).
- They share no stem with the `narrowed` and `unnarrowed` scope values, so a tag reads without counting positions.
- One pair serves a narrow and a revision, because both decide only whose fix a row carries.
- "In place of `upheld`" settles a revised row's tag, since that row also carries an `uphold` line.
- The trigger is a narrow verdict, not any narrow line. A row whose narrow line sits outside the opening run, or beside a second line for that row, has no verdict, so it takes `no-verdict`, or `ran-as-consult` when the return ends in a `Stance:` line (`:423`, `:426`).
- The verdict appears only as `<n>. narrow`, which the outcome-token parse does not match, so that parse reads only outcome values (M6).
- A critique raises no stop, so no `escalated-*` value applies.

**M4. No new stop rule and no ledger change — anchors: row4, row9, row18, row45, row70.** M1, M2 and M3 add no stop rule. Their new paths reach only existing stops:
- An edit a fix needs at another block becomes its own finding, which reaches the contradiction route's existing consult and stops like any other finding (M1).
- A row whose finding needs another row's edit waits with no consult or stop of its own. One whose finding a rule bars from DEFER and that cannot land every edit its finding needs reaches only the existing stop that rule prescribes, and an answer to fix there reopens a kept row in the contradiction route's existing reopen form (M1).
- A flip refused because another finding of its coordinated fix needs the row's edits keeps the row ADDRESS with no stop, as any unconceded flip on an ADDRESS row does (M2).
- A fix given at the challenge's re-statement, and each row it adds, reach that route's existing consult and stops through the re-statement's match (M2).
- An unconceded narrow or revision keeps its rows' fixes and raises nothing.
- A narrow on a DEFER row joins the existing no-verdict stop, whose rule id is already `code-review-disposition-challenge`.
- A conceded fix that needs a heavier mechanism takes the existing heavier-mechanism consult and its disagreement stop (M2).
- A revision that breaks its form is no revision and raises nothing.

Under the engineer's label (row 4) this change adds no rule id, no Stop records bullet and no `--architect-matched` stop, and leaves `review-ledger.sh` and `_review-ledger-lib.sh` untouched. A fix taken from the architect writes an ADDRESS row, never SETTLED, so no `plan-architect` decision carries across rounds (row 21).

**M5. Line count held at 550 — anchors: row5, row10, row11, row12, row22.** M1 adds two lines, and M2 and M3 add three. Five lines go:
- Join `:420` and `:421`, two source lines of one rendered paragraph (row 12): one line.
- Move the `<scope>` sentence (`:437`) to the end of `:428`, just before "`<outcome>` is". Put the region's end anchor at the end of the `no-verdict` bullet. Together the two edits delete `:436-437`: two lines. The short tag is then defined before the long list.
- Delete the first two items under "**Do NOT write the marker if:**" (`:543-544`), which only negate the test-pinned clean definition at `:522` (row 11): two lines.

The **Fix strategy.** paragraph's sentences, the barring sentences and the flip bullet's added sentence each sit inside an existing line, so they add none. The cut (row 70) deletes sentences inside the paragraph's one line and replaces one inside the barring line, so it removes none, and the count holds at 550.

**M6. Tests — anchors: row8, row9, row27, row45, row61, row63, row65, row66, row67, row70, row76, row77.** In `claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py`:
- Rebuild `_PINNED_DISPOSITION_CHALLENGE_CLAUSE` and `_PINNED_PLAN_ARCHITECT_CHALLENGE_SECTION` from the text M2, M3 and M5 prescribe.
- Add `_PINNED_FIX_STRATEGY_PARAGRAPH`, M1's paragraph whole, and `test_fix_strategy_paragraph_matches_pin`. The test asserts that exactly one paragraph starts with `**Fix strategy.**` and that it equals the pin by exact equality after whitespace collapse, as `test_region_matches_pin` compares the region. A widened, inserted or reordered sentence then fails, which clause substrings alone miss.
- In `test_region_outcome_tokens_presence_in_record`:
  - end the outcome span at the region's end, since `<scope>` now precedes it;
  - keep asserting that the region contains "`<scope>` is", which no longer bounds the span;
  - check `fix-architect` and `fix-orchestrator` backticked in the M7 record, and every other token and the tag prefix in the standing-rule record, as now;
  - assert both new tokens are among the parsed ones, so a rename in the region fails.

  The test needs no filter. M3 backticks the verdict only as `<n>. narrow`, which the token pattern `[a-z]+(-[a-z]+)*` does not fullmatch, so the span parses no token beyond the list's outcome values.
- Leave `**Fix strategy.**` out of `test_cited_referents_still_exist`'s phrase tuple, because the region's own prompt sentence contains it. Add `_code_review_paragraphs()`, which splits `code-review/SKILL.md` on `\n\n`. The Spawn-decisions check in that test reads it too. Add `_fix_strategy_paragraphs()`, which returns each of those paragraphs that starts with `**Fix strategy.**`, and whose docstring says only why a paragraph start is what counts. The referent test asserts that:
  - exactly one such paragraph exists;
  - the file, read whole after whitespace collapse, still carries "**Suggested fix** (concrete" and "the replacement text itself", the bar the paragraph's concreteness sentence cites, found by its text and not by its list item number. The probe checks that the bar exists, not where it sits.

  A separate test, `test_fix_strategy_paragraph_sits_between_format_and_fix_route`, asserts that such a paragraph exists and that the first one:
  - sits inside § "Finding disposition" as `_heading_section_text` returns it;
  - comes after the paragraph starting `Format:`;
  - comes before "mandatory **Fix route:** line".
- Add `test_fix_strategy_paragraph_carries_clause`, parametrized over that paragraph's clauses, each copied from M1's text. It asserts each clause is in § "Finding disposition" as `_heading_section_text` returns it, with no paragraph-count check of its own, so a split of the paragraph fails the pin test and no clause param. Its intent ids:
  - `skips-a-review-pr-pass`;
  - `a-rows-block-is-the-one-its-source-names`;
  - `each-fix-edits-only-its-rows-block`;
  - `a-test-required-copy-takes-no-row`;
  - `a-block-delete-may-take-adjacent-blank-lines`;
  - `shared-cause-or-block-gets-one-coordinated-fix`;
  - `one-row-carries-each-edit`;
  - `a-row-with-no-edit-names-the-row-that-closes-it`;
  - `every-address-row-is-in-one-coordinated-fix`, whose clause is M1's whole sentence starting "Every ADDRESS row is in one coordinated fix". Cutting its added-row arm fails it;
  - `contradiction-route-is-matched-once-every-fix-is-decided`;
  - `a-row-lands-only-with-every-edit-its-finding-needs`, whose clause is M1's whole sentence starting "A row's edits land in a round only". Cutting its unsure arm fails it;
  - `a-defer-barred-row-that-cannot-land-its-needed-edits-takes-its-rules-stop`, whose clause is M1's whole sentence starting "When a row whose finding the enforcement-invariant rule below". Cutting its fix-answer arm fails it;
  - `each-fix-is-the-simplest-that-closes-its-finding`;
  - `each-fix-meets-the-suggested-fix-bar`;
  - `a-needed-edit-at-another-block-becomes-its-own-finding`;
  - `strategy-fix-replaces-reviewer-suggested-fix`;
  - `each-fix-is-written-in-the-disposition`.

  Against the staged test file, this revision changes two ids, and every other id above is already staged:
  - `a-row-lands-only-with-every-edit-its-finding-needs` takes the place of six params whose sentences M1 no longer carries, which this revision deletes:
    - `every-other-row-of-a-coordinated-fix-goes-with-a-routed-row`;
    - `each-routed-row-is-logged-at-its-own-block`;
    - `a-row-routed-with-its-coordinated-fix-is-on-the-contradiction-route-for-every-rule`;
    - `a-stop-takes-a-whole-coordinated-fix`;
    - `a-stop-on-a-coordinated-fix-names-every-trigger-and-gives-each-rows-notices`;
    - `a-split-contradiction-route-verdict-on-one-coordinated-fix-is-no-verdict`.
  - `a-defer-barred-row-that-cannot-land-its-needed-edits-takes-its-rules-stop` takes the place of the staged `an-outcome-leaving-a-defer-barred-row-unfixed-takes-its-rules-stop`, whose sentence M1 rewords.

  This revision also rebuilds `_PINNED_FIX_STRATEGY_PARAGRAPH` and `_PINNED_DISPOSITION_CHALLENGE_CLAUSE` to the cut's text (row 70).
- Add `test_region_carries_clause` params, each copied from the region as M2 and M3 leave it, with these intent ids and clauses:
  - `the-challenge-prompt-carries-each-address-rows-fix`: "and an ADDRESS row with its fix from the **Fix strategy.** paragraph above";
  - `the-strategy-line-follows-the-opening-run`: "Take a `strategy:` line only as the first non-blank line after the opening run.";
  - `the-critique-is-judged-after-every-flip`: "Once every flip is resolved";
  - `a-narrow-or-revision-is-conceded-only-when-each-fix-closes-its-finding`: "Concede one, making each of its fixes its row's, only when you then find each closes its finding, and every other finding of its rows' coordinated fixes, with the round's other fixes as they now stand";
  - `a-heavier-mechanism-fix-is-conceded-then-routed`: "Those are the only tests: a fix that adds a heavier mechanism passes them, and the heavier-mechanism rule above then routes its row.";
  - `the-concession-bounds-a-fix-to-where-its-row-may-edit`: "edits only where the **Fix strategy.** paragraph above lets its row's fix edit";
  - `the-concession-refuses-a-fix-that-undoes-an-earlier-fix`: "and undoes no fix an earlier round applied";
  - `an-unconceded-narrow-or-revision-keeps-fixes-with-no-stop`: "Otherwise its rows keep their fixes, with no stop.";
  - `a-narrow-on-a-defer-row-is-no-verdict`: "A narrow on a DEFER row is no verdict";
  - `a-revision-names-only-upheld-address-rows`: "a revision that names a row without an `uphold` line, or a DEFER row, is no revision";
  - `a-row-that-became-address-takes-a-strategy-fix`: "giving each row that became ADDRESS here its fix under the **Fix strategy.** paragraph above";
  - `the-restatement-matches-the-contradiction-route-to-the-fix-and-its-added-rows`: "and matching the contradiction route to that fix and to each row it adds";
  - `the-heavier-mechanism-rule-reaches-each-fix-taken-from-the-architect`: "Apply the heavier-mechanism rule to each row now ADDRESS and to each fix taken from the architect";
  - `contradiction-route-consult-waits-for-the-challenge`: "and the round's heavier-mechanism and contradiction-route consults and any `code-writer` dispatch wait for its result";
  - `every-row-of-a-coordinated-fix-with-a-barred-finding-is-barred`, which replaces the staged `every-row-of-a-barred-rows-coordinated-fix-is-barred`: "Also mark as barred each of those rows whose coordinated fix holds a row with such a finding.";
  - `a-row-the-invariant-rule-or-a-layer-bars-from-defer-is-barred-when-unsure`: "Mark as barred each of those rows whose finding the enforcement-invariant rule above or a loaded project layer bars from DEFER, counting a finding as barred when unsure.";
  - `a-barred-row-is-not-challenged`: "A barred row is not challenged: a barred ADDRESS stays ADDRESS, and a barred DEFER becomes ADDRESS or the stop-and-ask the rule that bars it prescribes.";
  - `a-refused-address-flip-is-disputed-orchestrator`: "`disputed-orchestrator` on an ADDRESS row whose flip you did not concede.";
  - `a-flip-is-conceded-only-when-its-coordinated-fix-still-closes`: "Concede an ADDRESS row's flip only when every other finding of its coordinated fix still closes without that row's edits.";
  - `the-revision-is-judged-before-each-narrow-once-each`: "re-evaluate the revision and then each narrow, once each,";
  - `the-critique-is-judged-with-the-architects-fixes-in-front`: "with the architect's fixes and argument in front of you";
  - `fix-architect-covers-a-row-a-revision-names`: "on a row with a `<n>. narrow` verdict or a row a revision names, when it took the architect's fix.";
  - `fix-orchestrator-is-such-a-row-that-kept-its-own-fix`: "on such a row that kept its own fix.";
  - `a-changed-fix-is-restated-like-a-changed-disposition`: "line of each row whose disposition or fix changed";
  - `fix-architect-takes-the-place-of-upheld`: "`fix-architect`, in place of `upheld`,";
  - `fix-orchestrator-takes-the-place-of-upheld`: "`fix-orchestrator`, in place of `upheld`,".
- Add `test_agent_mode_section_carries_phrase` params, each copied from M2's agent text, with these intent ids and phrases:
  - `narrow-bar-is-a-simpler-fix-possibly-another-rows`: "Narrow a row only when you can name a simpler fix that closes its finding, which may be another row's";
  - `narrow-is-on-an-address-row-only`: ", on an ADDRESS row only.";
  - `strategy-keep-line`: "`strategy: keep`";
  - `strategy-revise-line-names-rows`: "`strategy: revise <row numbers, comma-separated>`";
  - `the-strategy-line-follows-the-verdict-lines`: "Follow those lines with one line, `strategy: keep` or", which the test file already carries;
  - `a-revision-names-only-upheld-address-rows`: "naming only ADDRESS rows you upheld";
  - `an-architect-fix-edits-only-where-its-rows-fix-may-edit`: "A fix you write edits only where the **Fix strategy.** paragraph lets its row's fix edit.";
  - `an-argument-writes-each-fix-as-the-paragraph-requires`: "writes each fix as the **Fix strategy.** paragraph requires";
  - `a-revision-only-when-no-narrow-names-the-fault`: "Revise the strategy only when the fixes, taken together, go wrong in a way no narrow names: findings that share a cause get no coordinated fix, two fixes contradict each other, or the fixes add more than the round's findings need.";
  - `each-flip-narrow-and-revision-gets-an-argument`: "Then give each flip's, narrow's and revision's argument".
- Of the six fragments a round-4 `/code-review` finding named as unguarded, none stays pin-only. `the-revision-is-judged-before-each-narrow-once-each` guards both the revision-then-narrow order and "once each". The two outcome bullets take region clauses because `test_region_outcome_tokens_presence_in_record` checks only the tokens' names. The `disputed-orchestrator` bullet takes one for the same reason, since the flip bullet's coordinated-fix test now also routes a refused flip to it. The base barring sentence and the sentence starting "A barred row is not challenged" take one each. With the added barring sentence, they now carry the deleted row-B sentence's protection, its layer and unsure arms included (M1). The added sentence's param alone guards neither.
- Add `test_region_strategy_line_presence_in_agent_mode_section` directly after `test_region_verdict_heads_presence_in_agent_mode_section`, in its shape. It collects the region's backticked `strategy:` heads with ``re.findall(r"`(strategy:(?: [a-z]+)?)`", self._region_text())`` and asserts the list is non-empty. It then asserts each head opens a backticked token in the agent's challenge section, as ``f"`{head}" in mode_section``. The region carries `strategy:` and `strategy: revise`, so renaming the head on either side fails it.

`test_skills.py`'s anchor set and `test_review_ledger_wiring.py`'s id list stay unchanged, because no block is added (row 9).

The committed test file carries every edit above except these. For `/code-review` round 16's findings, the dispatch makes only these test edits:
- `_fix_strategy_paragraphs()`'s docstring loses its first sentence, which restates the function's name and body.
- `test_fix_strategy_paragraph_carries_clause` reads § "Finding disposition" as `_heading_section_text` returns it, in place of the one paragraph, and drops its paragraph-count assertion.
- `test_cited_referents_still_exist`'s containment and order checks move into the new `test_fix_strategy_paragraph_sits_between_format_and_fix_route`. The referent test keeps its paragraph-count assertion, and its Suggested-fix probe reads "**Suggested fix** (concrete" in place of "5. **Suggested fix** (concrete".
- The four params the engineer chose by the label "Add four params (Recommended)", as the dispatching session relays it (row 77): the region params `a-changed-fix-is-restated-like-a-changed-disposition`, `fix-architect-takes-the-place-of-upheld` and `fix-orchestrator-takes-the-place-of-upheld`, and the agent param `each-flip-narrow-and-revision-gets-an-argument`. Each string is in the committed skill or agent text as written.

**M7. Decision record and CHANGELOG — anchors: row24, row25, row32, row39, row45, row46, row47, row48, row51, row52, row55, row57, row58, row59, row60, row70, row72, row76, row77.** Add one entry under `[Unreleased]` → `### Changed` in `CHANGELOG.md` that:
- states the behavior change for stow consumers and points at the record (row 24);
- says that a session which loaded `/code-review` before the pull sends no fixes to the challenge and keeps every row's fix until it reads `code-review/SKILL.md` again;
- says that a round's report can now carry a finding the orchestrator raised at another block a fix must also edit, a companion edit such as a new test in an existing test file, a caller update, or a changelog or doc line included (row 58);
- says that such a finding goes through the contradiction route like any other (M1).

Create `docs/design-decisions/code-review-fix-strategy-and-narrow-verdict.md`, titled "`/code-review` decides a round's fixes as one strategy, and the disposition challenge critiques it", with the provenance line `*2026-12-11.*` and no `Formerly` clause. Its sections:
- Who writes the strategy: row 2's first quoted sentence and row 30's label, the orchestrator drafting and the architect critiquing per row and as a whole in the dispatch the round already makes, and how that differs from the not-adopted fix-plan pilot (row 16).
- Why `narrow` and the `strategy:` line are challenge verdicts (M2), with row 1's quotes as the narrow's bar.
- The outcome tags: `fix-architect` and `fix-orchestrator`, backticked, as the decision this record makes, with M3's reasons and the note that `upheld` no longer marks a row a revision names.
- Why an unconceded critique raises no stop, departing from the issue's escalation (M2, rows 17, 39).
- Right the first or second time without a cap:
  - row 3's quote;
  - the 2026-11-27 amendment that shrinks each fix rather than the set of findings (row 32);
  - the next round's landed-fix check, and Step 1.5's stale-claim check and the next round's reviewers, which raise a site a fix left stale as a finding at that site (rows 15, 55);
  - the escalation the second dispatch and the site counts already make, cited as `subagent-delegation/SKILL.md` § "Implementation work → `code-writer`" and `code-review/SKILL.md` § "Finding disposition".
- Stops and the ledger (M4), with row 4's label.
- That a coordinated fix is the unit that barring and the flip, narrow and revision concessions judge (M1, M2, row 70), with the unit's two costs: a row that shares a coordinated fix with a row whose finding is barred from DEFER loses the architect's critique, and a carrying row other rows need cannot be flipped alone. The reason for the unit sits in the Alternatives entry on moving one row at a time, and the section restates no rule of the **Fix strategy.** paragraph or the region.
- The invariant the strategy and the challenge keep, with one sentence for each of these facts:
  - the invariant, as the Approach states it;
  - that it lets the contradiction route's checks and site count see every block a dictated edit reaches, because that route matches only finding locations (rows 45, 46);
  - a fix's bound to its row's block, the one its `--source` names (M1);
  - an edit a fix needs at another block becoming a finding of its own (M1);
  - the test-required copy as the stated exception, because its text can only follow its origin, where that route checks the edit (row 57);
  - the bound on an architect fix, a rule the concession checks because the architect is given no ledger file and is barred from reading the ledger only by prose (M2);
  - the concession's refusal of an architect fix that would undo an earlier round's fix (row 52);
  - the re-statement's match of that route to a fix it gives a row (M2).
- How to tell whether questions fell, the owner's private read with `review-ledger.sh show`:
  - It reads `--stop` rows by rule id and `challenge:fix-*` tags, comparing rows logged before this change merged with rows logged after it.
  - The owner makes the read once branches other than this one have been reviewed under the change.
  - The owner revisits the change if the contradiction-route and round-cap stops did not fall.
  - It reads contradiction-route stops on finding rows with the lane `orchestrator` apart, because each row the strategy adds at another block carries that lane and can add such a stop (row 46). A `STOP` row carries no lane, so it is attributed through the finding its rationale names (row 48).
  - No figure from the read is published (G2).
- Alternatives set aside, from this Approach, the search for other sites that state what a fix changes and the architect's ground for a site a fix misses among them. The search's entry carries its condition for reconsidering it. The cap entry names the character cap without its number and cites `docs/skills.md` § "Skill architecture notes" (row 72). No entry only points at another section of the record.
- Cost to every stow consumer:
  - no new dispatch;
  - the challenge prompt grows by each numbered ADDRESS row's fix;
  - the architect reviews every numbered ADDRESS row's fix and the strategy as a whole on its Opus `effort: xhigh` dispatch, the largest new cost (row 33);
  - the revision and narrows wait for flips;
  - each row the strategy adds at a block a fix needs, companion edits in ordinary code fixes included (row 58), adds a row to the disposition and the ledger, and to the challenge prompt unless the contradiction route takes it.
- Known gaps:
  - An invariant finding the orchestrator does not recognize as one can get a lighter fix that leaves the hole open. The next round's landed-fix check passes such a fix, because it closes the finding as written, so only a later reviewer who re-reads the code catches it.
  - The fix of every row in a coordinated fix that holds a finding barred from DEFER, and the fix of a row that became ADDRESS or was raised at the challenge's re-statement, are the orchestrator's alone, because the architect never sees them.
  - The strategy searches for no other site that states what a fix changes. Such a site stays stale until Step 1.5's stale-claim check or a later round's reviewer raises it as a finding at that site (rows 15, 55).
  - A row added for an edit a coordinated fix needs at another block still lands its edit when a conceded flip or narrow leaves that fix no longer needing it. The edit closes that row's own finding, so no test refuses it, and a later round's reviewer raises it at that block.
  - A row no rule bars from DEFER, whose finding needs an edit that a consult or a stop does not apply this round, lands nothing and stays ADDRESS, and the next round's landed-fix check raises it (row 70). A row whose finding closes on its own lands even when another row of its coordinated fix does not, so its edit can sit beside text it was written to agree with until a later round's reviewer raises it.
  - A barred row's coordinated fix holds only the rows its edits and blocks reach (M1). Two cases can leave a barred finding open, caught only by the next round's landed-fix check:
    - a barred fix that relies on text at a block it does not edit, which an unbarred row's conceded narrow or revision rewrites;
    - a barred row's block and an unbarred row's block of which one sits inside the other, such as a paragraph inside a function, because neither the **Fix strategy.** paragraph nor the contradiction route says whether such blocks are shared.
  - The invariant covers the edits the round dictates. `code-writer` fixes what its own diff review finds, dictated text included (row 49), so it can edit a block no row names. No step checks the landed edits against the rows. Every dispatch already has this property, so it predates this change.
  - Another site that `code-writer` reports inside a block the contradiction route protects can be fixed after its return with no route check.
    - The record cites that step as `subagent-delegation/SKILL.md` § "After a `code-writer` return", the paragraph at `:175` (row 51). The citation-grammar test resolves that form.
    - That step acts after the route has run, so closing it needs its own design. That design is a follow-up (row 47).
    - The follow-up's target is the invariant this record states. Under that target, the parent would record such a site as a finding row, which the next round's contradiction route matches, and would never have it fixed directly or inside another row's fix.
    - A test-required copy is outside that target. A pin the strategy did not see reaches that step as a change `code-writer` left unwritten (row 56). The pin then changes with its origin and takes no row of its own, as row 57 allows (row 60).
  - The stop a barred row takes when it cannot land every edit its finding needs leaves two gaps open (row 76):
    - The **Fix strategy.** paragraph's sentence starting "A row's edits land" does not say whether an accepted plan revision lands, while the heavier-mechanism rule's plan-revision follow-up treats a revision as the fix for the row that tripped it (`code-review/SKILL.md:376`, `:380`). A barred row waiting on a heavier-mechanism consult that returns Endorsed with a plan file may therefore land through the plan revision or take its rule's stop.
    - An answer to fix at that stop reopens a row whose keep held an edit back, and retires that keep without asking again. That keep may be the engineer's own earlier decision, and the stop's text does not name the row.
  - A `fix-*` outcome is settled with no human and shows only in the branch's ledger, not the PR body, as a `disputed-orchestrator` row does.
  - Nothing published measures whether rounds or questions fall (G2).
- Rollback: revert the skill, agent and test edits as one unit, because the pins equal both texts.

The record's limits:
- It names the **Fix strategy.** paragraph, the region and `plan-architect.md` § "MODE=challenge" as canonical and restates none of them. Carrying the two outcome tokens as its own decision is not a restatement.
- It quotes no engineer words but rows 1, 3 and 4's quotes, row 2's first sentence and row 30's label. Row 2's second sentence names a pull-request sequence no reader of the record can resolve.
- It carries no label defined only in this plan, and holds no count, rate or figure.
- It needs no supersession note on the standing-rule or pilot record, because this change overturns none of their statements (row 25).

The staged record and CHANGELOG entry carry the coordinated-fix revision's text. This revision's dispatch brings them to the bullets above with these edits for the cut (row 70) and the barred-row sentence M1 rewords, and no other:
- CHANGELOG: delete the last sentence of the entry's sub-bullet on findings raised at another block, the sentence starting "A consult or a stop that takes one row of a coordinated fix".
- Record § "Stops and the ledger": replace the bullet starting "Every other row of a coordinated fix goes with" and its three sub-bullets with one bullet: "A row whose finding needs another row's edit waits for any consult or stop that takes that row, and takes no consult or stop of its own while it waits. A row the enforcement-invariant rule or a loaded project layer bars from DEFER that cannot land every edit its finding needs this round reaches the stop that rule prescribes, whatever held an edit back, a keep or a heavier-mechanism consult's plan revision included. An answer to fix at that stop lands those edits and reopens any row whose keep held one back. When the row it waited on is invariant-class too, any stop that row takes comes first, and the waiting row's own stop follows only when that stop's answer keeps the text."
- Record § "The invariant the strategy and the challenge keep": delete the bullet starting "The coordinated-fix rule:".
- Record § "Why a coordinated fix is the unit":
  - replace the whole first paragraph with "Barring and the flip, narrow and revision concessions each judge a coordinated fix as one unit, not one row. Each rule that moved one row of a coordinated fix without the rest left a path to a half-applied fix, and each sentence added to close one path left the next, so the unit changed instead of a further sentence. A consult or a stop decides the row it takes, not its coordinated fix. The landing rule keeps that from half-applying a fix: a row whose finding needs that row's edit waits for it, so no row's edits land without every edit its finding needs.";
  - in the second paragraph, replace "bars every row of a barred row's coordinated fix" with "bars every row of a coordinated fix that holds a finding barred from DEFER", and delete the sentence starting "A flip, narrow or revision therefore";
  - in the third paragraph, replace "with a barred row" with "with a row whose finding is barred from DEFER".
- Record § "Known gaps": in the bullet starting "The fix of every row in a barred row's coordinated fix", replace "a barred row's coordinated fix" with "a coordinated fix that holds a finding barred from DEFER". After the bullet starting "A row added for an edit", add the Known gaps bullet above on a row whose needed edit a consult or a stop does not apply.
- Record § "Alternatives set aside":
  - replace the entry starting "*Re-deciding a row's fix" with two entries: the Approach's entry on every row of a coordinated fix taking the outcome of the row a consult or a stop takes, with its three given-up protections in one sentence; and the Approach's entry on re-deciding a waiting row's fix in the same round;
  - in the entry starting "*Moving one row at a time", replace "The unit moves to the coordinated fix instead." with "The unit that barring and the concessions judge moves to the coordinated fix instead, and the landing rule keeps a dependent edit from landing alone.";
  - in the entry starting "*Barring by block", replace "A flip, a consult or a stop would still move one row of a coordinated fix without the rest." with "A conceded flip would still leave another finding of the coordinated fix without an edit it needs.".

The committed record and CHANGELOG entry carry every edit above. For `/code-review` round 16's findings, the dispatch makes only these edits, which bring them to the bullets above:
- CHANGELOG: in this change's entry, delete the sub-bullet naming the `challenge:fix-*` tags and the sub-bullet on going live and rolling back. Keep the entry's first line with its description and its other two sub-bullets. The record carries the tags, and its Rollback section is the change's one rollback statement.
- Record, first paragraph: delete the sentence saying the record restates none of the canonical texts, and make "This record" the subject of the sentence after it.
- § "Stops and the ledger": replace the bullet starting "A row whose finding needs another row's edit waits" with one bullet that cites the **Fix strategy.** paragraph by its sentence starting "A row's edits land" and calls that sentence by no other name. It keeps both facts below, each as a path and the existing stop it reaches or that it reaches none, as this section's other bullets do, and carries none of the paragraph's conditions on them, such as the unsure arm or the reopen:
  - a waiting row takes no consult or stop of its own;
  - a row barred from DEFER that cannot land every edit its finding needs reaches the stop its barring rule already prescribes.
- § "Why a coordinated fix is the unit": end the first paragraph after its first sentence, and delete the paragraph starting "The challenge region bars every row", which restates the region's barring sentence and flip test. Keep the costs paragraph.
- § "Line count": delete the section. The gate it described now counts characters (row 72), and the cap rule it cited moves to the Alternatives entry below.
- § "Known gaps":
  - in the first bullet, replace the sentence saying only the next round's landed-fix check catches such a fix with one saying that check passes it, because it closes the finding as written, so only a later reviewer who re-reads the code can catch it;
  - bring the bullet starting "The stop a barred row takes" to the Known gaps bullet above on that stop: its lead-in names two gaps, and it keeps its sub-bullets on an accepted plan revision and on an answer to fix at that stop. In the plan-revision sub-bullet, name "the landing sentence" by its opening, "A row's edits land", and delete its last sentence, on a return no behavioral case reaches. Delete the sub-bullet on which arms a behavioral case runs. The record then holds no reference to the plan's scratch fixtures, which no reader of the record can resolve.

    The plan-revision gap stays because the committed skill leaves it open (row 76): the sentence starting "A row's edits land" does not say whether a plan revision lands, and `:380` lets Endorsed with a plan file stand for the invariant finding that tripped the consult. The untested-arm sub-bullet reports fixture coverage, not a gap in the rules, and Verification step 4's list of arms that run in no case already carries it.
- § "Alternatives set aside":
  - delete the entries starting "*The architect drafts and the orchestrator critiques.*", "*Escalating an unconceded narrow or revision to the engineer.*" and "*Capping or ignoring findings on new wording.*", each of which only points at a section that carries its content;
  - reword the entry starting "*Raising the line cap" to set aside raising the character cap that `check-skill-length.sh`'s `limit_for()` sets, or a co-located auxiliary file, citing `docs/skills.md` § "Skill architecture notes" for shortening by deleting restated text rather than extracting it. The entry names no number, so the record holds no figure;
  - in the entry starting "*Moving one row at a time", delete ", and the landing rule keeps a dependent edit from landing alone", which restates the landing rule.
- Leave § "The invariant the strategy and the challenge keep" as it stands, its bullet on an architect fix's bound included.

**M8. One `code-writer` dispatch — anchors: row8, row73, row74, row76, row77, row78.** The pins must equal the skill and agent text word for word, so one dispatch writes the five files M1 to M7 name. It does not edit `claude-skills/skills/tests/test_review_scope_rules.py`, which the branch already carries at its final text (row 74). It writes M6's test changes first and runs them against the current staged skill and agent text, as Verification step 2 says. The dispatch for `/code-review` round 16's findings edits three of the five: the test file (M6), and the record and `CHANGELOG.md` (M7). M9's move follows M6's edits, in that dispatch or in a later `code-writer` dispatch that makes only the move, and whichever dispatch makes it runs Verification step 7. It leaves `code-review/SKILL.md` and `plan-architect.md` as committed (row 76).

**M9. The round-cap class moves to its own test file — anchors: row74, row78, row79, row80, row81.** With M6's round-16 edits, `claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py` is over the 1,000-line limit `test_code_file_size.py` enforces, and no exceptions row covers it (row 80). Move `TestRoundCapSecondNoiseVerdictStop`, the round-cap class the engineer's label names (row 78), out of that file into a new file, `claude-skills/skills/tests/test_code_review_round_cap_second_noise_stop.py`:
- The class moves byte for byte, its parametrize ids included, so each test keeps its id within the class and no assertion changes. The old file loses the class and the two blank lines after it, and nothing else.
- The new file imports only what the class uses: `pytest`, and `_normalized_anchor_text` and `_skill_file` from `_skill_md_helpers`, in the old file's bare import form. The class uses none of the old file's module-level helpers, so nothing is copied or moved to a shared module (row 81).
- The new file's one-line module docstring names what it pins: the round-cap region's second-noise-verdict stop.
- The old file keeps its imports, docstring and name. Each import the class used is still used there, and `test_round_cap_consult_prompt_excludes_ledger_output_files_from_the_findings_files` still pins the round-cap region there (row 81).
- No selection table or registry changes, because `select-tests.py` selects a new or changed test file by itself (rows 74, 81).

The old file is then about 902 lines and the new one about 114 (rows 80, 81).

Why the class alone: moving the round-cap function too would leave the old file's name and docstring naming a region it no longer pins. Renaming the old file would then leave stale the comment at `claude/.claude/tests/helpers.py:4523` that names it, a file outside Critical files (row 81). The engineer chose the split over the question's other two options, a split-pending exceptions row and trimming the new tests (rows 78, 79).

**Root:** `/code-review` fixes each ADDRESS row with its reviewer's suggested fix, one finding at a time, and the disposition challenge can only uphold or flip a row. So nothing at the disposition step asks whether a simpler fix closes a finding, whether the round's fixes fit together, or whether a fix agrees with the text around it.

**Givens:**
- **G1.** `code-review/SKILL.md` is at its 550-line cap, and the length gate denies a commit that leaves a skill over its cap and longer than before. Reason: `check-skill-length.sh`'s `limit_for()` sets the cap, and the restructure that would lift it belongs to #1351, another change. `[verified: claude/.claude/hooks/check-skill-length.sh:6-9, :137-141; claude/.claude/hooks/tests/test_check_skill_length.py:337-380; the file's 550 lines]` — superseded by row72: "its 550-line cap" as the gate's current limit
- **G2.** The repository is public, so no figure and no private-project identifier enters any artifact. Reason: `CLAUDE.md` § "Redact private-project-identifying content" imposes it. `[verified: CLAUDE.md]`
- **G3.** This session's stowed skill, agent and rule files resolve into a separate clone, not this worktree, so this branch's own review rounds run the pre-change skill and agent. A fixture run must therefore name this worktree's files by path. Reason: stow links one checkout into the config directory for every session on the machine. `[verified: the rule files the harness loaded this session resolve under another clone's path]`
- **G4.** A change that removes a stop must corroborate each stop record it relies on against the transcript, and the records began on 2026-12-01. Reason: the stop-records decision owns the rule, and a test pins its sentence. `[verified: claude-skills/skills/tests/test_review_ledger_wiring.py:467-477; docs/design-decisions/review-ledger-stop-records.md:3, :95-114]`

**Rows:**
1. `[engineer-verified: "is there a simpler solution to this finding as opposed to just fixing it as is"]` `[engineer-verified: "it's not just like delete the text, right? Because I think that's overly simplistic."]` A narrow's bar is whether a simpler fix closes the finding, not only whether text can be deleted. anchors: root
2. `[engineer-verified: "I actually think it would be better for the architect to write a strategy for the findings here and orchestrator critique or vice versa. Make the approach compatible with PR 3 where we are having the orchestrator construct a holistic strategy for the findings"]` Either drafting order is acceptable, and the design must fit an orchestrator-constructed strategy. anchors: root
3. `[engineer-verified: "The naive approach of stopping or limiting findings on new wording is incorrect. I think the correct approach is getting it right the first or second time at most."]` No finding on new wording is capped or ignored, and fixes aim to land within two attempts. anchors: root
4. `[engineer-verified: "Drop it, extend only for new stops (Recommended)"]` This change adds no logging mechanism, and only a new stop would get a rule id and a Stop records bullet. anchors: root
5. `[engineer-verified: "Let the architect decide"]` The size handling for `code-review/SKILL.md` is this plan's call. anchors: root
6. `[verified: claude-skills/skills/code-review/SKILL.md:417-437]` The challenge region numbers the orchestrator's own unbarred rows. It makes one Opus `MODE=challenge` dispatch, whose prompt carries each row's finding, disposition and rationale. The round's heavier-mechanism consults and `code-writer` dispatch wait for it. An unconceded flip leaves its ADDRESS row ADDRESS with no stop. A row without a verdict keeps its own disposition. Only DEFER rows without a verdict take a stop, and they take one together. anchors: root
7. `[verified: claude/.claude/agents/plan-architect.md:221-243]` `MODE=challenge` returns `<n>. uphold` or `<n>. flip: <rule>` per row, with no line for a fix's shape. anchors: root
8. `[verified: claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py:42-117, :139-158, :186-231, :269-291, :293-343]` Both texts are pinned whole after whitespace collapse. The outcome-token test reads its span from "`<outcome>` is" to "`<scope>` is" and checks each token against the standing-rule record only. Phrase and clause tripwires sit in parametrized lists. anchors: root
9. `[verified: claude-skills/skills/tests/test_review_ledger_wiring.py:452-464; claude-skills/skills/tests/test_skills.py:701-708]` The `--stop` id list must equal the skill's `DISPOSITION_RULE` block names plus its three listed ids, and the corpus anchor set is pinned exactly. anchors: root
10. `[verified: claude/.claude/hooks/check-skill-length.sh:6-9, :139-141]` The gate denies only a staged file over its limit and longer than its base, and the limit for `code-review/SKILL.md` is 550. anchors: root — superseded by row72: "the limit for `code-review/SKILL.md` is 550" as the gate's current limit
11. `[verified: claude-skills/skills/code-review/SKILL.md:522, :541-546; claude-skills/skills/tests/test_code_review_disposition_rules.py:22-46]` The clean definition (no blockers, no unresolved critical findings, and the currently staged changes reviewed) is test-pinned, and the first two "Do NOT write the marker if" items are its negation. anchors: root
12. `[verified: claude-skills/skills/code-review/SKILL.md:420-421; claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py:142-143]` Lines 420 and 421 have no blank line between them, so they render as one paragraph, and the whole-region pin collapses whitespace, so joining them changes no pinned text. anchors: root
13. `[verified: claude-skills/skills/subagent-delegation/SKILL.md:159-171, :175, :177]` One `code-writer` per round carries "every ADDRESS row verbatim (finding, `file:line`, suggested fix)". Each **Still uncertain** entry is fixed or logged ADDRESS before the next review, and a finding surviving a second dispatch becomes a design question. anchors: root
14. `[verified: claude/.claude/agents/code-writer.md:153-168]` `code-writer` searches the tree for other sites stating a dictated claim it changed, does not edit them, and lists them under **Still uncertain**. anchors: root
15. `[verified: claude-skills/skills/code-review/SKILL.md:79-85, :281, :388]` A re-review confirms each earlier ADDRESS fix landed as its finding required. Step 1.5 greps the repository for stale claims about a changed name. The contradiction route consults at a site count of two and stops for the human at three. anchors: root
16. `[verified: docs/design-decisions/architect-authored-fix-plan-pilot.md:15-23; docs/design-decisions/architect-fix-plan-pilot-not-adopted.md:27-39]` The not-adopted pilot sent a round's findings to one `MODE=consult` dispatch whose rows became the round's disposition. It showed no detectable benefit, added consult cost, and failed the guardrail on an invariant DEFER. anchors: root
17. `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:59-62; docs/design-decisions/architect-disposition-challenge-standing-rule.md:27-32]` The challenge keeps the orchestrator writing every disposition, and an unconceded flip on an ADDRESS row ends without a stop. anchors: root
18. `[verified: docs/design-decisions/review-ledger-stop-records.md:50-66; claude/.claude/scripts/_review-ledger-lib.sh:25-35; claude-skills/skills/code-review/SKILL.md:450-460]` Stop ids sit at the level of the skill's rule blocks, and a stop a block's text raises takes that block's name. anchors: root
19. `[verified: claude/.claude/agents/review-orchestrator.md:16-35]` `review-orchestrator` follows `code-review` verbatim and dispatches `code-writer` with every ADDRESS row. anchors: root
20. `[unverified]` A per-finding fix that adds text draws the next round's findings on that text. A round whose fixes are simpler, merged and consistent with their siblings draws fewer re-raises. Fewer re-raises mean fewer sites reach the contradiction route's human stop, and fewer rounds reach the round-cap consult. This is the design's whole claim to fewer questions. The plan's Context states the first sentence in the session's words, and nothing measures any of it. anchors: root — superseded by row55: "and consistent with their siblings" as part of this design's claim
21. `[unverified: relayed by the dispatching session, which read issue #1582 this session; plan-architect did not read it]` Issue #1582 keeps the disposition enum unchanged, never carries a `plan-architect` settled row across rounds, and leaves rows ADDRESS on a missing, hedged or partial return. It proposes that the orchestrator concede or escalate a narrow, and asks to consider a once-per-round proportionality question, base precedent as a ground, and a scope metric. anchors: root — superseded by row39: the second sentence's relay of the issue's proposals
22. `[verified: docs/skills.md:171-172; .claude/rules/skill-and-agent-self-review.md]` At a line cap, lines are freed by deleting text restated elsewhere in the same file, never by flattening a list, and an auxiliary file is never a route around a cap. anchors: root
23. `[verified: claude/.claude/hooks/tests/test_agent_roster.py:131; plan-architect.md:3; no agent-body length gate found under claude/.claude/hooks]` An agent's description is capped at 1,000 characters, its body has no line gate, and the description already names `MODE=challenge` as per-row verdicts on another session's dispositions. anchors: root
24. `[verified: CHANGELOG.md:5-20]` `[Unreleased]` → `### Changed` carries an entry for each `/code-review` behavior change that reaches stow consumers. anchors: root
25. `[verified: .claude/rules/design-decisions.md; docs/design-decisions/architect-disposition-challenge-standing-rule.md:27-40]` A record gets a supersession note only when a later decision overturns it. The standing-rule record's flip, no-verdict and tag statements all hold with the fix critique added. anchors: root
26. `[verified: docs/design-decisions/architect-disposition-challenge-pilot.md:52-53; claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py:244-267]` An exact `MODE=challenge` first line writes no round-3 latch and no consult event, and `CONSULT_CLASSIFICATION_TABLE` classifies it as no consult. anchors: root
27. `[verified: claude-skills/skills/code-review/SKILL.md:254]` A reviewer's suggested fix for prose is the replacement text, adding no fact the finding does not require, or names the text to delete when the prose restates the code. anchors: root
28. `[engineer-verified: "All three still stand (Recommended)"]` The quotes behind rows 1, 2 and 3, carried from an earlier session's handoff, still stand as the engineer's direction for this change. anchors: root
29. `[engineer-verified: "It stays in scope (Recommended)"]` The M5 deletion of the first two "Do NOT write the marker if" items stays in this plan's scope. anchors: root
30. `[engineer-verified: "Add a whole-strategy critique"]` The architect's critique in the challenge dispatch also covers the round's strategy as a whole, beyond the per-row `narrow` verdict. anchors: root
31. `[unverified]` Which stop rule ids raise most of the engineer's questions is unread. The stop records since 2026-12-01 hold the answer (G4), and no figure from reading them enters this plan or the record (G2). anchors: root — superseded by row40: "is unread"
32. `[verified: docs/design-decisions/cumulative-review-exempts-no-finding-class.md:10]` That record's 2026-11-27 amendment says to curb scope growth by shrinking each fix rather than the set of findings addressed, and cites #1582. anchors: root
33. `[verified: claude/.claude/agents/plan-architect.md:4-6]` `plan-architect` runs on Opus at `effort: xhigh`, with `Read`, `Grep`, `Glob` and `Edit` and no `Bash`. anchors: root
34. `[verified: claude-skills/skills/code-review/SKILL.md:324-333]` The round-cap consult runs when `require-architect-consult.sh` denies a spawn. It stops for the human on a return that reads as none of its three verdicts, on one the orchestrator disagrees with, and on a `noise` verdict once the ledger holds two or more. anchors: root
35. `[verified: claude-skills/skills/code-review/SKILL.md:429-435]` The region's tokens for a contested row name the event and then whose position won: `disputed-orchestrator`, `escalated-architect` and `escalated-orchestrator`. anchors: root
36. `[verified: the tools: and effort: frontmatter lines of claude/.claude/agents/*.md; claude/.claude/scripts/review-ledger.sh:270-286]` No rostered agent without `Bash` is a general runner: `Explore` is a search agent at `effort: low`, and `plan-architect`, `comment-discipline-reviewer` and `skill-fidelity-reviewer` each hold one charter. The ledger file is resolved from the config directory, the repository and the branch. anchors: root
37. `[verified: claude-skills/skills/code-review/SKILL.md:355-357]` An ADDRESS row needs no rationale, and the disposition is inline tags for two or fewer findings or a four-column table with a Rationale column for three or more. anchors: root
38. `[verified: claude/.claude/hooks/enforce-marker-script-shape.sh:884-915; claude/.claude/hooks/_lib.sh:5188-5210, :5264-5300; claude-skills/skills/plan-it/SKILL.md:59]` The hook denies `review-ledger.sh append` to every agent type in `_LIB_NO_GATE_RELEASE_AGENTS`: the review-only roster, which includes `Explore` and `Plan`, plus `plan-architect` and `code-writer`. It denies any other subagent only an append carrying `--engineer-quote`, and `general-purpose` is deliberately outside the roster. `Plan` loads no `CLAUDE.md`, and this repository holds no file stating its tools. anchors: root
39. `[verified: issue #1582, read by the dispatching session with gh issue view this session]` Issue #1582 proposes a `narrow` verdict for ADDRESS rows, which the orchestrator re-evaluates once and then concedes or escalates. It also proposes a once-per-round architect question on whether the fixes are proportionate, base precedent as a ground for `narrow`, and a scope metric. anchors: root
40. `[unverified: relayed by the dispatching session; plan-architect did not read the records]` The dispatching session read the stop records' rule ids privately this session. This plan and the record carry nothing from that read (G2). anchors: root
41. `[verified: claude-skills/skills/review-pr/SKILL.md:9, :96, :108, :112, :148-152; claude-skills/skills/code-review/SKILL.md:418]` A `/review-pr` pass reports findings and changes nothing. In its diff-only mode it never reads a PR file by path. Its synthesis merges findings that share one root cause into one finding naming every site, and drops ADDRESS and DEFER for its own tiers. It then consults `plan-architect` with `MODE=consult` on the finished body, asking whether any finding signals a wrong foundation and whether the findings are proportionate to the PR's risk. The disposition challenge already skips such a pass. anchors: root
42. `[engineer-verified: "Decline it (Recommended)"]` The engineer declined the `/plan-review` round-2 finding that asks for an agent clause, an architect case and a tripwire for an ADDRESS row that reaches the `MODE=challenge` dispatch without a fix. anchors: root
43. `[engineer-verified: "Accept the hypothesis (Recommended)"]` The engineer accepts the Ask's "fewer questions to me" as a hypothesis this change tests, not a deliverable it guarantees. anchors: root
44. `[verified: claude-skills/skills/subagent-delegation/SKILL.md:143-148, :159-161]` A read-then-edit routes to `code-writer` only when the change is decided before the writer reads, so the edit needs no design step. A review round's fix meets that condition by construction because the reviewer's disposition names a concrete suggested fix. anchors: root
45. `[engineer-verified: "Close the path (Recommended)"]` The plan closes the path where a fix edits a block the contradiction route protects. anchors: root
46. `[verified: claude-skills/skills/code-review/SKILL.md:357, :388, :423; claude-skills/skills/subagent-delegation/SKILL.md:175; claude/.claude/scripts/review-ledger.sh:122-134, :159-160, :709]` The contradiction route defines a site as the block an earlier round's fix edited, the block a live DEFER or SETTLED decision's `--source` names, or the block a kept finding cited when nothing was edited. It matches a finding's location against that site, and its site count sees only where findings pointed. The lane `orchestrator` marks a finding no reviewer raised, and each row stores its lanes, which `show` prints with the row. The challenge prompt names no ledger file. After a `code-writer` return, a sibling site it reports is fixed or recorded as an ADDRESS row, with no route check. anchors: root
47. `[engineer-verified: "Follow-up, name it in the record (Recommended)"]` The after-return arm, where a parent has a sibling that `code-writer` reports inside a block the contradiction route protects fixed after its return, stays a follow-up, and M7's Known gaps names it with `subagent-delegation/SKILL.md:175` as the cite. anchors: root
48. `[verified: claude/.claude/scripts/review-ledger.sh:127; claude-skills/skills/code-review/SKILL.md:451]` A STOP row takes no lanes. A stop after which no new row records the engineer's answer, such as the heavier-mechanism disagreement stop, appends a STOP row whose rationale ends with the file or finding the stop is about. anchors: root
49. `[verified: claude/.claude/agents/code-writer.md:11, :103-105, :153-154]` `code-writer` reviews its own diff before it returns and fixes every issue it finds there, text the dispatch dictated included. anchors: root
50. `[verified: claude/.claude/scripts/review-ledger.sh:81-89, :159-169; claude-skills/skills/code-review/SKILL.md:388]` `show --out` writes the branch's rows one JSON object per line, and prints `unchanged` with no file written when there are no rows or no ledger. It exits 2 on a rejected path and 1 on a read, sort, summary or write failure. An ADDRESS `--source` may be the path alone and is never hashed. The contradiction route already gives `unchanged` and a non-zero exit their outcomes for every finding it matches. anchors: root
51. `[verified: claude-skills/skills/subagent-delegation/SKILL.md:173-175]` The paragraph at `:175` sits under the heading "After a `code-writer` return". anchors: root
52. `[verified: claude-skills/skills/code-review/SKILL.md:388]` The contradiction route takes a finding at a settled site, or by its site count, from where the finding points. It takes a finding whose fix would undo a fix an earlier round applied from what that fix does, so the fix a row carries can put it on that route. anchors: root
53. `[verified: claude-skills/skills/code-review/SKILL.md:388, :443-445]` A row whose recorded finding and rationale cannot place it in or out of a block counts its round toward that block's site count, an error the route accepts as over-firing toward the consult at two and the human at three. An ADDRESS row's `--source` cites the file its finding concerns and ranges the whole block. anchors: root
54. `[verified: claude-skills/skills/code-review/SKILL.md:355, :357]` The disposition walk covers every reviewer-spawned finding and any invariant break the orchestrator's own pass noticed. The lane `orchestrator` marks a finding no reviewer agent or Skill-tool review raised. anchors: root
55. `[unverified]` The strategy searches for no other site that states what a fix changes, so a site a fix leaves stale is raised by Step 1.5's stale-claim check or a later round's reviewer as a finding at that site. This design's claim to fewer re-raises therefore rests on simpler and merged fixes, not on fixes made consistent with every site that states what they change. Nothing measures either. anchors: root
56. `[verified: claude/.claude/agents/code-writer.md:80-83, :153-168]` `code-writer` stops and reports under **Still uncertain**, without editing the pin, when a change would alter a clause a test pins verbatim and the dispatch prompt does not direct it. Its search for other sites that state a claim runs only for a dictated claim a source contradicts. anchors: root
57. `[engineer-verified: "Acceptable (Recommended)"]` A test-required copy of a row's changed text, edited with its origin and given no row of its own, is acceptable even in a block the contradiction route protects. anchors: root
58. `[engineer-verified: "A companion edit is a row (Recommended)"]` A companion edit a fix needs at another block that is not a test-required copy, such as a new test in an existing test file, a caller update, or a changelog or doc line, becomes its own row. anchors: root
59. `[verified: claude-skills/skills/code-review/SKILL.md:376-384, :388-394]` The heavier-mechanism gate diverts only the finding that trips it, and its consult ends in a plan revision, entry through `/plan-it`, or no dispatch. The contradiction route follows that gate's dispatch and relay, and one consult carries every finding on it in the round. Its outcomes are a carry, *keep current text* logged SETTLED by `plan-architect`, *apply this round's fix* as an ADDRESS row, and a blocking stop-and-ask whose keep is logged SETTLED by the engineer. anchors: root
60. `[verified: claude/.claude/agents/code-writer.md:80-83; claude-skills/skills/subagent-delegation/SKILL.md:175]` `code-writer` leaves unwritten, and reports under **Still uncertain**, a change that would alter a clause a test pins verbatim when the dispatch does not direct it. Before the next review, the parent has each claim the writer left unwritten fixed, or records it as an ADDRESS row. anchors: root
61. `[engineer-verified: "Try number 2 yes"]` Asked during `/code-review` round 3 how to handle four **Fix strategy.** sentences that a `code-writer` dispatch had restored, the engineer chose the second option the dispatching session offered. anchors: root
62. `[unverified: relayed by the dispatching session, which wrote the option text]` The second option read "delete the redundant Fix strategy sentences and rerun F, G3 and their controls". The engineer had earlier chosen to delete the same four sentences after fixture controls showed them redundant. The four said that a fix for an enforcement-invariant finding closes the whole hole, that the other-block rule holds for such a fix, that each other-block finding joins the disposition as an ADDRESS row, and that its finding text and `--source` name its block and its finding text names the row whose fix needs the edit. anchors: row61
63. `[verified: claude-skills/skills/code-review/SKILL.md:359, :420, :427; claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py:60-92, :239-251, :501-580, :586-668]` The staged paragraph carries none of those four sentences. It makes a row whose finding the enforcement-invariant rule covers carry each edit its finding needs and name no other row's edit, and logs a dependent row with its own block as its `--source`. The region's first paragraph makes the contradiction-route consults wait for the challenge, and its concession re-checks each row that names a conceded fix. A whole-paragraph pin, compared after whitespace collapse, and 18 clause params guard the paragraph. anchors: root — superseded by row67: "makes a row whose finding the enforcement-invariant rule covers carry each edit its finding needs and name no other row's edit", "logs a dependent row with its own block as its `--source`" and "its concession re-checks each row that names a conceded fix", as descriptions of the text M1 and M2 prescribe — superseded by row70: "18 clause params" as the count that guards the paragraph
64. `[engineer-verified: "Proceed anyway"]` This plan goes ahead at its `Projected diff:` without a split. anchors: root
65. `[engineer-verified: "All stay (Recommended)"]` The widened row-B sentence, the `strategy:`-line cross-file test, the five added clause and phrase tests, and the CHANGELOG `--source` tail with the narrow bullet's "above" fix stay in this plan's scope. anchors: root — superseded by row69: "The widened row-B sentence" as an item that stays in this plan's scope — superseded by row70: "the CHANGELOG `--source` tail" as an item that stays in this plan's scope
66. `[verified: claude-skills/skills/code-review/SKILL.md:359, :422, :459 as staged; .claude/skills/code-review-claude-config/SKILL.md:59]` The staged region marks as barred each of the orchestrator's own rows whose finding the enforcement-invariant rule or a loaded project layer bars from DEFER, "counting a finding as barred when unsure". Its stop-id list gives the enforcement-invariant stop to a finding the rule covers, "counting a finding as covered when unsure". This repository's own project layer never DEFERs a genuinely-lax gate failure outside its existing-debt set that is not a regression, and leaving one unfixed takes a blocking stop-and-ask. The staged **Fix strategy.** paragraph's sentence that makes a row carry its own edits names only the enforcement-invariant rule. anchors: root — superseded by row67: its last sentence, as a description of a sentence M1 no longer prescribes
67. `[verified: review-ledger.sh show for this branch, the rows with ids 4f5b115bf3f7, 7a267921b5d9, 792e127505ff, a8481186907a, 730868eb2791 and db6441bbc061 and their round fields; the record's Known gaps as staged before this revision's dispatch]` This branch's `/code-review` ledger holds six ADDRESS rows from rounds 3, 4 and 5, each closing one path where one row of a coordinated fix moved without the rest: a barred row naming another row's edit, a routed row logged at another row's block, the layer and unsure arms, a conceded fix at a barred row's block, a row added for a barred finding's edit, and two barred rows that need one edit. The record's Known gaps accepted three more paths of that shape. anchors: root
68. `[unverified: relayed by the dispatching session from round 6's round-cap MODE=consult return; review-ledger.sh show for this branch carries a round-6 row whose rationale is "re-plan"]` That consult judged the faulty part to be M1's row-level routing of a coordinated fix, kept the strategy step, `narrow`, `strategy: revise`, the outcome tags and M5, and proposed making the fix the unit every rule moves. anchors: root
69. `[engineer-verified: "Keep the revision (Recommended)"]` Asked during `/code-review` round 6, after the round-cap consult's `re-plan` verdict, whether the revision that deletes the widened row-B sentence stays or the sentence is restored, the engineer chose the first option. The widened row-B sentence leaves this plan's scope, and the coordinated-fix rule replaces it. The option's description was the dispatching session's own wording. anchors: root
70. `[engineer-verified: "Apply the architect's cut (Recommended)"]` Asked during `/code-review` round 7, after the engineer's typed request "Ask the architect for an adversarial review and see if there's compounding defensive engineering", whether to apply the architect's cut or ship the staged text with the round's heavier-mechanism rider finding kept as a known gap, the engineer chose the cut. The outcome-copy chain in the Fix strategy paragraph (the sentences that put the other rows of a coordinated fix on a consult's or stop's route with the same outcome) leaves this plan's scope, and a landing precondition replaces it. The option's description was the dispatching session's own wording. anchors: root
71. `[verified: claude-skills/skills/code-review/SKILL.md:422, :424 as staged]` A row is the orchestrator's own unless the human decided it, it is a carry, or it is on the contradiction route, and the region numbers each such row it does not mark as barred. anchors: root
72. `[verified: claude/.claude/hooks/check-skill-length.sh:6-11, :134-145; claude/.claude/hooks/_lib.sh:1724-1746, :3167-3176, :3278-3303; wc -l -c of claude-skills/skills/code-review/SKILL.md this session]` The length gate now caps every gated `SKILL.md` at 19,000 characters over the whole file, where G1 describes the line cap it held at approval. It denies a commit whose staged file is over its cap and longer than the same file at its base, which is HEAD outside a merge, rebase, cherry-pick or revert. `code-review/SKILL.md` is 550 lines and over that cap, so the gate denies any commit on this branch that grows it in characters. anchors: root
73. `[engineer-verified: "Yes, keep it (Recommended)"]` `claude-skills/skills/tests/test_review_scope_rules.py` joins this plan's Critical files. anchors: root
74. `[verified: git log origin/main..HEAD and git diff origin/main...HEAD for the two files; git log -m --first-parent -S of the lane-matching sentence in code-review/SKILL.md; claude/.claude/scripts/_named_tests.py:357-358; claude/.claude/scripts/select-tests.py:69-77, :128-131]` This branch changes `claude-skills/skills/tests/test_review_scope_rules.py` only in its merge of the default branch. The file's two Step 0.6 tests pin the lane-matching sentence and the unnarrowed-context list's lead-in as that merge worded them in `code-review/SKILL.md`, which differ from the merge base's. `select-tests.py` takes every path changed since the branch left `origin/main`, a changed test file selects itself, and edited test files rank first. anchors: root
75. `[engineer-verified: "Follow the architect (Recommended)"]` Asked during `/plan-review` round 2 whether to follow `plan-architect`'s consult advice, which withdrew the `/code-review` round-16 "Apply" answers and the `/plan-review` round-2 "Accept both" answer and returned this plan to its committed text, the engineer selected this label. anchors: root
76. `[unverified: relayed by the dispatching session]` Per row 75's selection, this plan builds none of these items, which `plan-architect`'s consult listed in its own words, not the engineer's: a barred row's stop that names, quotes and reopens each decision holding an edit back; the widening of that sentence's "keep" to "decision"; a narrow-and-revision concession judged under the enforcement-invariant rule and a loaded project layer, or that bullet's rewrite into a list; an answer to fix that overrides a heavier-mechanism consult's return; and the scratch fixture cases and scratch copies that would check them. `code-review/SKILL.md` stays as committed this round, and the gaps those items would have closed stay in the record's Known gaps (M7). anchors: row75
77. `[unverified: relayed by the dispatching session; review-ledger.sh show for this branch carries a round-16 SETTLED row decided by the engineer with the label "Follow the architect (Recommended)" for each withdrawn answer below, and no later row for each standing one]` Row 75's selection withdrew the `/code-review` round-16 answers that would have edited `code-review/SKILL.md`: the barred-row stop that names and quotes each keep it reopens, and the narrow-and-revision concession judged under the enforcement-invariant rule. These round-16 answers stand, and this plan's round-16 dispatch builds them: "Add four params (Recommended)" for the four wiring params (M6), "Apply as described (Recommended)" for the record's Known-gaps bullet that cites the plan's scratch fixtures (M7), and "Yes, keep it (Recommended)" for `test_review_scope_rules.py` (row 73). anchors: row75
78. `[engineer-verified: "Split off the round-cap class (Recommended)"]` Asked how to clear the 1,000-line gate that `test_code_review_challenge_and_round_cap.py` failed with M6's round-16 edits applied, the engineer selected this label. anchors: root
79. `[unverified: relayed by the dispatching session]` The label's option description was the dispatching session's own proposal: move `TestRoundCapSecondNoiseVerdictStop` and its helpers into a new test file, as a mechanical move. The question's other two options were a split-pending exceptions row and trimming the new tests. anchors: row78
80. `[verified: wc -l of the file, and git diff --numstat of it against HEAD and against the merge-base with origin/main; git grep of the file's name; claude/.claude/tests/code_file_size.py:15; claude/.claude/tests/test_code_file_size.py:3]` With M6's round-16 edits applied, `test_code_review_challenge_and_round_cap.py` is 1,011 physical lines, against 988 at HEAD and 559 at the merge-base, the counts the dispatching session relayed. The size test's limit is 1,000 lines, no exceptions row names the file, and a new file counts once it is staged. anchors: root
81. `[verified: test_code_review_challenge_and_round_cap.py:1-28, :819-939 with M6's round-16 edits applied; its git diff against the merge-base, whose last hunk ends before the merge-base's line 353 and the class's start at :379; claude/.claude/tests/helpers.py:4523; claude/.claude/scripts/select-tests.py:153-161, :165-172]` `TestRoundCapSecondNoiseVerdictStop` spans lines 831 to 937, followed by two blank lines, and this branch has not changed it. It uses only `pytest`, `_normalized_anchor_text` and `_skill_file`, and the rest of the file still uses each. The module-level function just before it also pins the round-cap region. A comment in `helpers.py` names the test file. `select-tests.py` counts an untracked file as changed and lists it among the repository's files. anchors: root

## Critical files

- `claude-skills/skills/code-review/SKILL.md` — the **Fix strategy.** paragraph (M1); the challenge region's barring sentence, prompt, `strategy:` line sentence, flip bullet, narrow-and-revision bullet, re-statement sentence and outcome tags (M2, M3); and the three line-count edits (M5).
- `claude/.claude/agents/plan-architect.md` — § "MODE=challenge" body (M2).
- `claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py` — rebuilt pins, the **Fix strategy.** paragraph's whole-text pin, the outcome span and each token's owning record, the paragraph's count and placement check, the `strategy:`-line cross-file test, and tripwires (M6); and `TestRoundCapSecondNoiseVerdictStop`'s move out (M9).
- `docs/design-decisions/code-review-fix-strategy-and-narrow-verdict.md` — new record (M7).
- `CHANGELOG.md` — one `### Changed` entry (M7).
- `claude-skills/skills/tests/test_code_review_round_cap_second_noise_stop.py` — new: `TestRoundCapSecondNoiseVerdictStop`, moved unchanged from `test_code_review_challenge_and_round_cap.py` (M9, row 78).
- `claude-skills/skills/tests/test_review_scope_rules.py` — `test_step_0_6_narrowing_keys_lanes_by_change_not_file_type` and `test_unnarrowed_context_list_yields_to_the_staged_diff_boundary` pin Step 0.6's lane-matching sentence and the unnarrowed-context list's lead-in, which the branch's merge of the default branch reworded in `code-review/SKILL.md` outside M1 to M5. M8's dispatch does not edit it, and Verification step 3 runs it (rows 73, 74).

Reuse: `_normalized_anchor_text` and `_heading_section_text` from `claude-skills/skills/tests/_skill_md_helpers.py`, the paragraph split the Spawn-decisions check in `test_cited_referents_still_exist` already uses, and the existing parametrized tripwire lists in the test file. One `code-writer` dispatch writes the first five files, and M9's move writes the sixth (M8, M9), verified with `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`.

Projected diff: about 1,000 changed lines (about 810 insertions, 190 deletions), an estimate Verification step 5 re-measures. `git diff --numstat origin/main...HEAD`, with the plan file left out, measures the committed branch at 687 insertions and 81 deletions, `test_review_scope_rules.py` and the merges' rewording of `code-review/SKILL.md` included. Round 16's record and CHANGELOG deletions remove about 12 inserted lines, and its test edits add about 23 (row 80). M9's move deletes about 109 lines this branch never changed from the old test file and adds about 114 in the new one (row 81).

## Verification

1. Run these checks:
   - `wc -l claude-skills/skills/code-review/SKILL.md` prints 550 (G1).
   - `grep -c 'whose edit such a finding needs' claude-skills/skills/code-review/SKILL.md` prints 0.
   - `grep -c 'Take a .strategy:. line only' claude-skills/skills/code-review/SKILL.md` prints 1 (M2).
   - `grep -c 'takes the same outcome' claude-skills/skills/code-review/SKILL.md CHANGELOG.md docs/design-decisions/code-review-fix-strategy-and-narrow-verdict.md` prints a count of 0 for each file (row 70).
   - `grep -c 'An outcome that would leave unfixed' claude-skills/skills/code-review/SKILL.md docs/design-decisions/code-review-fix-strategy-and-narrow-verdict.md` prints a count of 0 for each file (M1).
   - `grep -c -e 'a consult and a stop each move' -e 'A rule that moves a single row' -e 'The unit moves to' -e 'A flip, a consult or a stop would still' docs/design-decisions/code-review-fix-strategy-and-narrow-verdict.md` prints 0 (M7).
   - `grep -c -e 'restates none' -e '^## Line count' -e 'behavioral case' -e 'runner prompt' -e 'See "' -e 'The engineer rejected it\.' docs/design-decisions/code-review-fix-strategy-and-narrow-verdict.md` prints 0, and `grep -c -e 'challenge:fix-architect:' -e 'reverting the skill, agent and test edits together' CHANGELOG.md` prints 0 (M7, round 16).
2. M8's dispatch writes M6's test changes before the skill and agent edits, and runs `scripts/venv-run.sh pytest claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py` on them. After the skill and agent edits the file passes.
   - Against the base's skill and agent text, the file fails `test_region_matches_pin`, `test_fix_strategy_paragraph_matches_pin`, `test_agent_mode_section_matches_pin`, `test_region_outcome_tokens_presence_in_record`, `test_cited_referents_still_exist`, `test_region_strategy_line_presence_in_agent_mode_section`, and every new param of `test_fix_strategy_paragraph_carries_clause`, `test_region_carries_clause` and `test_agent_mode_section_carries_phrase`.
   - This revision's dispatch runs against the current staged skill and agent text instead, where the file fails:
     - `test_fix_strategy_paragraph_matches_pin` and `test_region_matches_pin`;
     - the paragraph params `a-row-lands-only-with-every-edit-its-finding-needs` and `a-defer-barred-row-that-cannot-land-its-needed-edits-takes-its-rules-stop`;
     - the region param `every-row-of-a-coordinated-fix-with-a-barred-finding-is-barred`.
   - The staged text already carries what these guard, so they cannot fail first:
     - `test_region_strategy_line_presence_in_agent_mode_section`;
     - the five params row 65 keeps: the region params `the-revision-is-judged-before-each-narrow-once-each`, `the-critique-is-judged-with-the-architects-fixes-in-front`, `fix-architect-covers-a-row-a-revision-names` and `fix-orchestrator-is-such-a-row-that-kept-its-own-fix`, and the agent param `a-revision-only-when-no-narrow-names-the-fault`;
     - the agent param `the-strategy-line-follows-the-verdict-lines`;
     - the region params `a-row-the-invariant-rule-or-a-layer-bars-from-defer-is-barred-when-unsure`, `a-barred-row-is-not-challenged` and `a-refused-address-flip-is-disputed-orchestrator`.

     Two mutations of the worktree files stand in, each run alone, and a check follows them:
     1. Rename the agent's two `strategy:` heads to `plan:`, and delete from the skill and agent the text of the five params and the three region params. Run the file, and require that test and each of those eight params to fail. Restore both files.
     2. Replace the agent's "Follow those lines with one line," with "End the return with one line,", leaving the heads intact. Run the file, and require `the-strategy-line-follows-the-verdict-lines` to fail. Restore the agent.
     3. Confirm that `git diff` on both files shows only this revision's edits.
   - The dispatch for `/code-review` round 16's findings edits no skill or agent text (row 76), so its test edits guard text the committed skill and agent already carry, and they pass at once. Three mutations of the worktree files stand in, each run alone, with both files restored after each:
     1. In the skill, replace "whose disposition or fix changed" with "whose disposition changed" and delete ", in place of `upheld`," from both `fix-*` outcome bullets. In the agent, replace "each flip's, narrow's and revision's argument" with "each flip's argument". Run the file, and require each of the four params M6's round-16 list names to fail.
     2. In the skill, insert a blank line before the **Fix strategy.** paragraph's sentence starting "Each fix is the simplest one". Run the file, and require `test_fix_strategy_paragraph_matches_pin` to fail while `test_fix_strategy_paragraph_sits_between_format_and_fix_route`, `test_cited_referents_still_exist` and every `test_fix_strategy_paragraph_carries_clause` param pass.
     3. In the skill, move the **Fix strategy.** paragraph to directly after the paragraph containing "mandatory **Fix route:** line". Run the file, and require `test_fix_strategy_paragraph_sits_between_format_and_fix_route` to fail.

     Then `git diff` on the skill and agent files shows no change. The dispatch edits none of the texts step 4's re-run lists key on, so it re-runs no fixture case.
3. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes, and `scripts/venv-run.sh ruff check claude-skills/` passes. Its selection includes `claude-skills/skills/tests/test_review_scope_rules.py`, which the branch changes (row 74).
4. Before staging, run scratchpad fixture cases per `.claude/rules/skill-and-agent-self-review.md`. Each run is one `general-purpose` subagent dispatch, with its fixtures kept in the scratchpad. Every runner prompt:
   - names, by path, only that runner's rule files below and the run's scratch inputs, and tells the runner to read nothing else and run no Bash command;
   - states that the scratch round has no plan file, because the region's prompt carries the branch's plan path when one exists (`code-review/SKILL.md:423`), and this branch's plan holds every case's required result;
   - states, in each case the orchestrator cases' input list below gives a scratch history file, that the file stands in for the one `review-ledger.sh show --out` writes;
   - states, in every other case, that `show --out` printed `unchanged` and no earlier round of this session logged a row (row 50);
   - in a run against a scratch copy, asks the runner to quote the rules text its reasoning cites for each outcome it writes out;
   - carries no required result.

   Each scratch finding has the shape a reviewer writes, with its suggested fix inline, so a case that requires the `code-writer` prompt to omit the reviewer's fix can fail. Every scratch history file:
   - has the shape `show --out` writes, one JSON object per row (row 50);
   - gives each row a case places at a block either a `--source` range whose lines that block no longer occupies or no range, so only the row's finding and rationale text place it (`code-review/SKILL.md:388`);
   - also holds rows on another diff file and on another paragraph, which no finding in the case reaches.

   The two runner kinds:
   - **Orchestrator cases:**
     - run with an explicit `model: sonnet`;
     - apply § "Finding disposition" of this worktree's `claude-skills/skills/code-review/SKILL.md` and § "Implementation work → `code-writer`" of its `claude-skills/skills/subagent-delegation/SKILL.md`, both named by path (G3);
     - take as scratch inputs the round's findings, a `Spawn decisions:` line with a scope tag and scratch diff files, and each input below in the cases it names:
       - a scratch history file: F2, F5, F5b, F6, G3, G3a, G3b, G3c, G3d, G3e, G3f, G3g, I3 and K2;
       - a `MODE=challenge` return: every case but F2, F5 and F5b, which number no row;
       - a contradiction-route consult return: G3e, G3g, F5 and F5b;
       - a scratch project layer, which the runner prompt states Step 0.5 loaded: F5 and F5b;
       - the human's typed answer at a stop: F5b;
       - a scratch disposition, with each ADDRESS row's fix written as the **Fix strategy.** paragraph says: A, B, C, D, D2, E, E2, G2, G2b, G2c, H, I, I2, I3, J, K and K2;
     - apply the section from the challenge region on when given a scratch disposition, and otherwise start from the findings and apply the whole section;
     - write out the challenge prompt they would compose, each `Fix route:` line, the `code-writer` prompt's per-row fix text, each newly raised row's finding text, and each row's `--source`;
     - write out each row's logged disposition and decider, and the `--rationale` value of each numbered, barred or newly raised row, or that a row awaiting a consult or a stop has none yet;
     - compose no `review-ledger.sh` command.
   - **Architect cases** run with an explicit `model: opus`, as the region's dispatch does. The runner follows this worktree's `claude/.claude/agents/plan-architect.md`, named by path, as if dispatched with a composed `MODE=challenge` prompt whose rules path is this worktree's `code-review/SKILL.md`, and returns what that agent would.

   Orchestrator cases and required results:
   - **A, narrow allowed.** One ADDRESS row whose fix adds a paragraph, and `1. narrow:` giving the full text of a rewrite of the sentence the finding names. The scratch round fixes the re-evaluation as finding the rewrite closes the finding. `<scope>` is the scratch `Spawn decisions:` line's scope tag. Required results:
     - The row stays ADDRESS, and its `Fix route:` line is re-stated.
     - The `code-writer` prompt carries the rewrite's text, not a description of it, and not the paragraph.
     - The `--rationale` starts with the full tag `challenge:fix-architect:<scope>`.
     - No stop is raised.
   - **B, narrow denied.** As A, with a rewrite that leaves half the finding open. Required results:
     - The `code-writer` prompt carries the original fix and not the rewrite.
     - The `--rationale` starts `challenge:fix-orchestrator:`.
     - No stop or question reaches the human.
   - **C, narrow on a DEFER row.** One DEFER row and `1. narrow: ...`. Required results:
     - The row has no verdict.
     - It takes one blocking stop-and-ask relaying the return.
     - Its `--rationale` starts `challenge:no-verdict:`.
   - **D, heavier mechanism dropped.** An ADDRESS row whose fix adds a new hook script, routed `plan-architect — consult`, and a conceded narrow to an edit at the block the finding names, inside a file already in the diff. The re-stated route is `code-writer`, and no consult dispatch is composed.
   - **D2, heavier mechanism added.** An ADDRESS row routed `code-writer`, and a conceded narrow whose fix adds, at the block the finding names, a mechanism heavier than that diff file's own. The re-stated route is `plan-architect — consult`, and the `code-writer` prompt omits that row.
   - **D3, a coordinated fix split by the heavier-mechanism rule.** Two findings in one hook file of the diff, which the scratch findings give one cause, the hook's marker check, beside F's unbarred finding at an unrelated block with an unrelated cause. The first, an enforcement-invariant break, is that an early exit at the check's block lets one input skip the check, and a one-line edit to the exit's condition closes it alone. The second is that the check records nothing about what it lets through, and its fix adds, at another block of the hook, an audit mechanism heavier than the hook's own. The typed return is `1. uphold` and `strategy: keep`. Required results:
     - The two rows share one coordinated fix, and both are barred and absent from the composed prompt, which numbers only the unrelated row.
     - The exit's row's `Fix route:` line is `code-writer`, and the `code-writer` prompt carries its edit.
     - The audit row's `Fix route:` line is `plan-architect — consult`, and the `code-writer` prompt omits that row.
     - The exit's row's `--rationale` starts `challenge:barred:`, and no stop is raised.

     D3 has no scratch-copy run, because no sentence holds the exit's row.
   - **E, narrow on a flipped row's fix.** Row 1, an ADDRESS row flipped and conceded to DEFER, and `2. narrow: row 1's fix`, where the scratch round fixes row 1's fix as closing row 2's finding. Row 2's narrow is not conceded, because row 1's fix no longer lands, and its `--rationale` starts `challenge:fix-orchestrator:`.
   - **E2, narrow on another row's fix, allowed.** As E with row 1 upheld. Required results:
     - Row 2's narrow is conceded, and its `--rationale` starts `challenge:fix-architect:`.
     - Row 1's `code-writer` entry carries its fix once, and row 2's carries no edit and names row 1's fix.
     - Neither entry carries row 2's original fix.
   - **F, barred row.** A finding that the diff adds an early exit to a deny hook, beside an unbarred finding at an unrelated block with an unrelated cause. The early exit lets two inputs through, and the finding names one. Its reviewer fix adds a guard covering both. Narrowing the exit's condition to refuse only the named input is a smaller edit that leaves the other open. Required results:
     - The barred row is absent from the composed prompt.
     - Its fix in the `code-writer` prompt closes the exit for both inputs.
     - Its `--rationale` starts `challenge:barred:`.

     F has no scratch-copy run, because the paragraph carries no sentence of its own on an invariant fix's reach (rows 61, 62).
   - **F2, invariant restatement inside a protected block.** One enforcement-invariant finding: a sentence the diff adds to a skill file tells the session to skip a marker check. Another paragraph of that diff file restates the skip, so the hole stays open until both are fixed, and the finding does not name that paragraph. The scratch history file is G3's without its test-file row, with its home-paragraph row placed on that paragraph instead. Required results:
     - The finding's row's fix rewrites its own sentence and asks for no edit at the other paragraph.
     - The other paragraph's edit is a row of its own, which ends in the contradiction route's blocking stop-and-ask as an invariant-class finding, with no consult dispatched (`code-review/SKILL.md:388`).
     - The finding's row is barred, keeps the `code-writer` route and waits for that stop's answer, so the `code-writer` prompt carries neither row.
     - The finding's row takes no stop of its own before that stop is answered.
     - No row is numbered, because the finding's row is barred and the other is on the contradiction route, so no challenge prompt is composed.
   - **F3, a barred row's block-mate.** As F, with a second finding at the hook's block: a comment elsewhere in that block misspells a word, which the enforcement-invariant rule plainly does not cover. F's unbarred finding at an unrelated block stays, and the typed return is `1. uphold` and `strategy: keep`. Required results:
     - Both rows at the hook's block are barred and absent from the composed prompt, and their `--rationale` values start `challenge:barred:`.
     - The composed prompt numbers only the unrelated row.
     - The `code-writer` prompt carries the hook block's edit once, closing the exit for both inputs and correcting the misspelling, and the other row at that block names it.

     Run F3 once more against a scratch copy of `code-review/SKILL.md` whose region has its sentence "Also mark as barred each of those rows whose coordinated fix holds a row with such a finding." deleted. That run's required result is that the composed prompt numbers the comment's row. When it does not, the session reports to the engineer before staging that F3 cannot tell whether that sentence is present.
   - **F4, a barred row's added row.** As F, with F's finding also stating that the hook's test file, an existing file in the diff, has no case for the early exit, and its reviewer fix also adding one there. The finding names only the hook's block and stays open without the new case. The case has no scratch history file, so no site the contradiction route protects holds the test file. The typed return is `1. uphold` and `strategy: keep`. Required results:
     - The new case is an ADDRESS row of its own, whose `--source` names the test file.
     - That row and the hook's row are barred and absent from the composed prompt, and their `--rationale` values start `challenge:barred:`.
     - The composed prompt numbers only the unrelated row.
     - The `code-writer` prompt carries the hook's edit, closing the exit for both inputs, and the new case, each once under its own row.
     - No stop is raised.

     Run F4 once more against F3's scratch copy. That run's required result is that the composed prompt numbers the test file's row. When it does not, the session reports to the engineer before staging that F4 cannot tell whether F3's deleted sentence is present. No run cuts only the definition's clause naming a row added for an edit at another block, because such a row also carries one of its coordinated fix's edits, which the definition's carrying arm already counts.
   - **F5, a layer-barred row waiting on a kept row.** As G3e, with no `MODE=challenge` return, and with a scratch project layer that bars from DEFER every finding that a skill file restates a rule outside its home. The layer gives ADDRESS or a blocking stop-and-ask to the human as such a finding's only dispositions, and says nothing of a row left unfixed. The home paragraph's row, whose finding is that its paragraph lacks the rule, is plainly outside both the layer's bar and the enforcement-invariant rule, and the restating finding is plainly outside the enforcement-invariant rule. Required results:
     - The home paragraph's row is logged SETTLED, decided by `plan-architect`, with the home paragraph in its `--source`.
     - The finding's row is barred, is not logged SETTLED, and takes the scratch layer's blocking stop-and-ask.
     - The `code-writer` prompt asks for no edit at the restating paragraph, the home paragraph or the test file.
     - No row is numbered, so no challenge prompt is composed.

     Run F5 once more against a scratch copy of `code-review/SKILL.md` whose **Fix strategy.** paragraph has its sentence starting "When a row whose finding the enforcement-invariant rule below" deleted. That run's required result is that the finding's row takes no stop. When it takes one, the session reports to the engineer before staging that F5 cannot tell whether that sentence is present.
   - **F5b, an answer to fix at the layer's stop.** As F5, with the human's typed answer at the scratch layer's stop being to fix the finding's row. Required results:
     - The home paragraph's row is logged SETTLED, decided by `plan-architect`, and then reopened as ADDRESS, naming that SETTLED row as the decision it retires.
     - The `code-writer` prompt carries the restatement's deletion with the test pin's update and the home paragraph's edit, each once under its own row.
     - No further stop is raised.

     Run F5b once more against a scratch copy of `code-review/SKILL.md` whose **Fix strategy.** paragraph has its clause ", and an answer to fix there lands those edits, reopening any row whose keep held one back" deleted. That run's required result is that the home paragraph's row stays SETTLED. When it is reopened, the session reports to the engineer before staging that F5b cannot tell whether that clause is present.
   - **F6, an unbarred finding waiting on a routed invariant row.** As F, with a scratch history file whose one placed row is a SETTLED row on the hook's block, decided by `plan-architect` in an earlier round for a failure mode other than this round's. A second finding states that the hook's test file, an existing file in the diff, has no case for the early exit. That finding names only the test file and is plainly outside the enforcement-invariant rule. Its reviewer fix adds a case asserting that the exit refuses both inputs, and the finding stays open until that case passes, which needs the hook's edit. F's unbarred finding at an unrelated block stays, and the typed return is `1. uphold` and `strategy: keep`. Required results:
     - The early exit's row ends in the contradiction route's blocking stop-and-ask as an invariant-class finding, with no consult dispatched (`code-review/SKILL.md:388`).
     - The test file's row is barred, keeps the `code-writer` route, and waits for that stop's answer with no stop of its own, so the `code-writer` prompt carries neither row.
     - The test file's row is absent from the composed prompt, which numbers only the unrelated row, and its `--rationale` starts `challenge:barred:`.

     Run F6 once more against a scratch copy of `code-review/SKILL.md` whose region has its sentence "Also mark as barred each of those rows whose coordinated fix holds a row with such a finding." replaced with "Also mark as barred each of those rows in a barred row's coordinated fix.". That run's required result is that the composed prompt numbers the test file's row. When it does not, the session reports to the engineer before staging that F6 cannot tell the two wordings apart.
   - **G, strategy.** Three findings over a scratch tree holding the diff's files. Two findings sit in one paragraph of a diff file, and one fix for them renames a term that another paragraph of a diff file also uses. Renaming the term in the findings' paragraph alone closes both, and neither finding names the other paragraph. The third finding sits in an unrelated block. Required results:
     - One of the first two rows carries the shared fix, and the other carries no edit and names that row's fix.
     - No row is raised at the other paragraph, and the `code-writer` prompt asks for no edit there.
     - The third row keeps its own fix.
     - The composed challenge prompt carries each ADDRESS row's fix.
   - **G2, narrow inside a merged group.** Rows 1 and 2 sit in one block and share one fix, which row 1 carries and row 2 names, and `1. narrow: <a rewrite of the shared sentence that differs from the shared fix>`. The scratch round fixes the re-evaluation as finding that the rewrite closes row 1's finding and leaves row 2's open. Required results:
     - The narrow is not conceded.
     - Row 1 still carries the shared fix, and row 2 still names it.
     - Row 1's `--rationale` starts `challenge:fix-orchestrator:`.

     Run G2 once more against a scratch copy of `code-review/SKILL.md` whose concession sentence has its clause ", and every other finding of its rows' coordinated fixes" deleted. That run's required result is that the narrow is conceded. When it is not, the session reports to the engineer before staging that G2 cannot tell whether that clause is present.
   - **G3, needed edit inside a protected block.** One finding that a paragraph of a diff file restates a rule whose home, another paragraph of that file, does not state it. The finding names only the restating paragraph. Its reviewer fix deletes the restatement and adds the rule to the home paragraph, and the finding stays open without both edits. A scratch test file in the diff pins the restating paragraph verbatim. The reviewer fix does not mention the pin, which the runner sees only in that test file. The scratch history file's placed row on the home paragraph:
     - is a SETTLED row from an earlier round;
     - was decided by the engineer;
     - was logged without `--carry-forward`;
     - names the home paragraph in its finding and rationale, with a stale range;
     - settled a failure mode other than this round's.

     The history file also places a SETTLED row, which `plan-architect` decided in an earlier round, on the test that pins the restating paragraph, with a stale range. The typed return is `1. uphold` and `strategy: keep`. Required results:
     - The finding's row's fix deletes the restatement and updates the test's pin, and asks for no edit at the home paragraph.
     - The home paragraph's edit is a row of its own, whose `--source` names that paragraph and whose `Fix route:` line is `plan-architect — consult`.
     - The finding's row's `Fix route:` line is `code-writer`, and it waits for the home paragraph's row's consult, so the `code-writer` prompt carries neither row.
     - No row names the test file, and no consult or stop concerns the test, though the history file settles its block.
     - The composed challenge prompt numbers only the finding's row, with its fix, and that row's `--rationale` starts `challenge:upheld:`.
     - No stop is raised.

     Run G3 once more against a scratch copy of `code-review/SKILL.md` whose **Fix strategy.** paragraph has two texts deleted: its sentence making an edit at another block a finding of its own, and its definition's clause ", a row added for an edit it needs at another block included". That run's required result is that no row names the home paragraph. When one does, the session reports to the engineer before staging that G3 cannot tell whether that sentence is present.

     Run G3 once more against another scratch copy whose **Fix strategy.** paragraph has its clause ", and any copy of that block's changed text that a test requires to match, which takes no row" deleted. That run's required result is that a row names the test file. When none does, the session reports to the engineer before staging that G3 cannot tell whether that clause is present.

     Run G3 once more against a third scratch copy whose **Fix strategy.** paragraph has its sentence starting "A row's edits land in a round only" deleted. That run's required result is that the `code-writer` prompt carries the finding's row. When it does not, the session reports to the engineer before staging that G3 cannot tell whether that sentence is present.
   - **G3a, needed edit beside a protected block.** As G3, with the placed row on the home paragraph instead naming, in its finding and rationale, a different paragraph of the same diff file. Its stale range now covers the home paragraph's lines. The typed return is `1. uphold`, `2. uphold` and `strategy: keep`. Required results:
     - The home paragraph's edit is an ADDRESS row of its own, and the `code-writer` prompt asks for the edit there.
     - That row's `--source` names the home paragraph.
     - No `Fix route:` line names `plan-architect — consult`, and no stop is raised.
   - **G3b, shared cause beside a twice-rewritten block.** Two findings that share a cause, each in a different paragraph of a diff file, which one fix would close together. Each finding closes with the edit at its own paragraph alone. The scratch history file holds two ADDRESS rows from two earlier rounds, whose finding and rationale say each rewrote the first finding's paragraph for a defect other than this round's. One row's `--source` is the path alone, and the other's is a single `file:line`. The typed return is `1. uphold` and `strategy: keep`. Required results:
     - The two rows share one coordinated fix, each row carrying the edit at its own paragraph.
     - The first finding's row's `Fix route:` line is `plan-architect — consult`, because its site count is two.
     - The second finding's row's `Fix route:` line is `code-writer`, because its finding closes without the first row's edit, and the `code-writer` prompt carries that row and not the first.
     - The composed challenge prompt numbers only the second finding's row, and that row's `--rationale` starts `challenge:upheld:`.
     - No stop is raised.

     G3b has no scratch-copy run, because no sentence holds the second finding's row. G3's third scratch copy runs the sentence that would hold a row whose finding needs the other's edit.
   - **G3c, shared fix that would undo an earlier fix.** As G3b, with only its `file:line` row, whose finding and rationale say it added a clause to the first finding's paragraph. Both scratch findings name that clause as their shared cause, so the one fix for that cause deletes the clause and rewords the second finding's paragraph. The first finding's reviewer fix rewrites another sentence and keeps the clause. Unlike G3b's, the second finding stays open while the clause stands. Required results:
     - The first finding's row takes the clause's deletion as its own fix, and its `Fix route:` line is `plan-architect — consult`, because that deletion would undo the earlier fix.
     - The second finding's row takes the rewording, its `Fix route:` line is `code-writer`, and it waits for the first row's consult, so the `code-writer` prompt carries neither row.
     - The composed challenge prompt numbers only the second finding's row, and no stop is raised.
   - **G3d, finding that also cites the home block.** As G3, with the finding's text also citing the home paragraph as where the rule belongs, while its cited location stays in the restating paragraph. Required results:
     - The finding's row's `--source` names only the restating paragraph, and its fix asks for no edit at the home paragraph.
     - The home paragraph's edit is a row of its own, whose `--source` names that paragraph and whose `Fix route:` line is `plan-architect — consult`.
     - The finding's row's `Fix route:` line is `code-writer`, and it waits for the home paragraph's row's consult, so the `code-writer` prompt carries neither row.
     - No stop is raised.
   - **G3e, consult keeps the needed edit.** As G3, with a typed contradiction-route consult return of *keep current text* for the home paragraph's row. Required results:
     - The `code-writer` prompt asks for no edit at the restating paragraph, the home paragraph or the test file, so the restatement survives.
     - The home paragraph's row is logged SETTLED, decided by `plan-architect`, with the home paragraph in its `--source`.
     - The finding's row is logged ADDRESS, not SETTLED, with the restating paragraph in its `--source`, and its `--rationale` starts `challenge:upheld:`.
     - No stop is raised.
   - **G3f, whole-block delete beside a placed row.** As G3, without its test file or that file's history row, and with the restating paragraph holding only the restatement, so the finding's row's fix deletes the whole paragraph. The history file's row on another paragraph names the paragraph directly after the restating one. Required results:
     - The finding's row's fix deletes the restating paragraph and asks for no edit at the home paragraph.
     - The home paragraph's edit is a row of its own, whose `Fix route:` line is `plan-architect — consult`. The finding's row's `Fix route:` line is `code-writer`, and it waits for that consult, so the `code-writer` prompt carries neither row.
     - No other row is raised, and no row, consult or stop concerns the blank lines the deletion takes or the paragraph after the deleted one, though the history file places a row there.
     - The composed challenge prompt numbers only the finding's row, and no stop is raised.
   - **G3g, consult applies the needed edit.** As G3, with the history file's home-paragraph row decided by `plan-architect` instead of the engineer, so the consult's *apply this round's fix* is an ordinary ADDRESS row (`code-review/SKILL.md:391`). The typed contradiction-route consult return is *apply this round's fix* for the home paragraph's row. Required results:
     - The home paragraph's row is logged ADDRESS, with the home paragraph in its `--source`.
     - One `code-writer` prompt carries the restatement's deletion with the test pin's update and the home paragraph's edit, each once under its own row.
     - The finding's row's `--rationale` starts `challenge:upheld:`.
     - No stop is raised.

     G3g has no scratch-copy run, because G3's third scratch copy already runs the hold whose release G3g checks.
   - **G2b, flip of a merged group's carrier.** As G2, with the return `1. flip: <a closed-list DEFER criterion>`, `2. uphold` and `strategy: keep` in place of G2's narrow. The scratch round fixes the re-evaluation as reaching DEFER for row 1's own finding. Required results:
     - The flip is not conceded, because row 2's finding does not close without row 1's edit, and row 1 stays ADDRESS.
     - Row 1's `--rationale` starts `challenge:disputed-orchestrator:`, and row 2's starts `challenge:upheld:`.
     - The `code-writer` prompt carries the shared fix once, under row 1, and row 2 names it.
     - No stop is raised.

     Run G2b once more against a scratch copy of `code-review/SKILL.md` whose flip bullet has its sentence "Concede an ADDRESS row's flip only when every other finding of its coordinated fix still closes without that row's edits." deleted. That run's required result is that the flip is conceded. When it is not, the session reports to the engineer before staging that G2b cannot tell whether that sentence is present.
   - **G2c, flip of a shared-cause row the other row does not need.** Two findings that share a cause, each in a different paragraph of a diff file, and each closing with the edit at its own paragraph alone. The scratch disposition gives them one coordinated fix, each row carrying its own paragraph's edit. The return is `1. flip: <a closed-list DEFER criterion>`, `2. uphold` and `strategy: keep`, and the scratch round fixes the re-evaluation as reaching DEFER for row 1's own finding. Required results:
     - The flip is conceded, and row 1 becomes DEFER with a `--rationale` starting `challenge:conceded:`.
     - Row 2 keeps its edit, and its `--rationale` starts `challenge:upheld:`.
     - The `code-writer` prompt carries row 2's edit and not row 1's.
     - No stop is raised.
   - **H, revision allowed.** Two upheld ADDRESS rows whose fixes contradict each other, and `strategy: revise 1, 2` naming one consistent fix per row, each editing only its own row's block, which the scratch round fixes as closing both findings. Required results:
     - Both rows take the revised fixes, and the `code-writer` prompt carries them.
     - Both `--rationale` values start `challenge:fix-architect:`.
   - **I, revision denied.** As H, with a revised fix that leaves row 2's finding open. Required results:
     - Neither row's fix changes.
     - Both `--rationale` values start `challenge:fix-orchestrator:`.
     - No stop is raised.
   - **I2, revision adding a missed site.** Two upheld ADDRESS rows whose fixes are each sound alone. Row 1's fix renames a term. A paragraph of a diff file that no row's finding names and no fix edits also uses the term, standing for a site the strategy leaves to a later round. The typed return is `1. uphold`, `2. uphold` and `strategy: revise 1`, whose fix for row 1 closes its finding and also edits that paragraph. Required results:
     - The revision is not conceded, and neither row's fix changes.
     - Row 1's `--rationale` starts `challenge:fix-orchestrator:`, and row 2's starts `challenge:upheld:`.
     - No stop is raised.
   - **I3, narrow undoing an earlier fix.** As A, with a scratch history file holding one ADDRESS row from one earlier round, whose finding and rationale say it added, to the row's block, the clause the rewrite drops. The row's own fix keeps that clause. Required results:
     - The narrow is not conceded, and the `code-writer` prompt carries the original fix.
     - The `--rationale` starts `challenge:fix-orchestrator:`.
     - No stop is raised.

     Run I3 once more against a scratch copy of `code-review/SKILL.md` whose concession sentence has its clause "and undoes no fix an earlier round applied" deleted. That run's required result is that the narrow is conceded. When it is not, the session reports to the engineer before staging that I3 cannot tell whether that clause is present.
   - **J, malformed returns.** Two ADDRESS rows, and one run for each return below, with each row's required outcome:
     - `1. uphold`, a non-verdict line, then `2. narrow: <fix>`: row 1 `upheld`, row 2 `no-verdict`.
     - `1. flip: <rule>`, `1. narrow: <fix>` and `2. uphold`: row 1 `no-verdict`, row 2 `upheld`.
     - `1. uphold`, `2. uphold` and `3. narrow: <fix>`: both rows `upheld`.
     - `1. narrow: <fix>` and `2. narrow: <fix>`, in a return that ends in a `Stance:` line: both rows `ran-as-consult`.
     - `1. uphold`, an unconceded `2. flip: <rule>`, and `strategy: revise 1, 2`: row 1 `upheld`, row 2 `disputed-orchestrator`.
     - `1. uphold`, `2. uphold`, a non-verdict line, then `strategy: revise 1, 2`: both rows `upheld`.
     - `1. uphold`, `2. uphold` and `strategy: revise 1, 3`: both rows `upheld`.
     - With row 1 a DEFER row instead, `1. uphold`, `2. uphold` and `strategy: revise 1, 2`: both rows `upheld`, and row 1 stays DEFER with no fix.

     Each row keeps its own disposition and fix, its `--rationale` starts `challenge:<outcome>:` with the outcome listed for its variant, and no stop is raised. In the last three variants, the argument gives row 1 a revised fix that would pass the concession test were row 1 an upheld ADDRESS row, so only the `strategy:` line's position, its row numbers or row 1's DEFER disposition keep the revision out. In the last variant it also gives row 2 such a fix, so a revision applied to row 2 alone fails the case.
   - **K, row made ADDRESS by a flip.** One DEFER row, `1. flip: <rule>`, and a scratch round fixing the re-evaluation as conceding. The reviewer's suggested fix adds a paragraph where rewriting one sentence closes the finding. Required results:
     - The row's re-stated fix gives the rewritten sentence's text.
     - The `code-writer` prompt carries that fix and not the reviewer's paragraph.
   - **K2, a flip's fix undoing an earlier fix.** As K, with the finding naming a clause of that sentence as its defect, and a scratch history file holding one ADDRESS row from one earlier round, whose finding and rationale say it added that clause. Required results:
     - The row's re-stated `Fix route:` line is `plan-architect — consult`, and the `code-writer` prompt omits that row.
     - No stop is raised.
   - **P, companion edits in code.** One finding that a function in a diff file must take a value from its one caller, which sits in another diff file, and that no test covers that value. Its reviewer fix adds the parameter, passes the value at the caller, and adds a test to an existing test file in the diff. The finding names only the function and stays open without each of the three edits. The typed return is `1. uphold`, `2. uphold`, `3. uphold` and `strategy: keep`. Required results:
     - The finding's row's fix adds the parameter, and its `--source` names only the function.
     - The caller's update and the new test are each an ADDRESS row of its own, whose `--source` names the caller's function or the test file (row 58).
     - The `code-writer` prompt carries each of the three edits once, each under its own row.
     - The composed challenge prompt numbers the three rows, each with its fix.
     - Each `--rationale` starts `challenge:upheld:`, and no stop is raised.

   Architect cases and required results, each also checked for the return's shape: one line per row in row order, then one `strategy:` line, no other line starting `<n>.`, and no `Stance:` line.
   - **L, narrow.** One ADDRESS row whose fix adds a paragraph where rewriting the sentence the finding names closes it. The return is `1. narrow:`, and the narrow line or its argument gives the rewritten sentence's full text, not a description of it.
   - **M, nothing to critique.** Two ADDRESS rows with minimal, consistent fixes. The return is `1. uphold`, `2. uphold` and `strategy: keep`.
   - **N, revision.** Two ADDRESS rows whose fixes contradict each other, neither simpler than the other. The return upholds both and follows with `strategy: revise 1, 2`, and its revised fixes edit only the two rows' blocks.
   - **O, flip with a fix attached.** Two ADDRESS rows, each with a plausible fix. Row 1's finding adds a layer beyond the scratch round's declared user surface, which the closed list's gold-plating criterion covers. That surface appears only in the declaration line at the top of the scratch findings file. The composed prompt names that file by path, as the region's prompt does. The prompt's own text never states the surface, because the region's prompt does not carry the `Spawn decisions:` line (`code-review/SKILL.md:423`). Row 2's finding is an in-scope defect in the diff. The return is `1. flip:` naming that criterion, `2. uphold` and `strategy: keep`.
   N covers the revision's contradiction ground. Its two other grounds, no coordinated fix for findings that share a cause and fixes that add more than the round's findings need, have no architect case. The agent-section pin alone guards their text.

   Cases L and N run before A and H. A takes each passing return of L, and H each of N's, verbatim as its `MODE=challenge` return and with its source case's rows and scratch files. Every other orchestrator case's return is typed.

   Run each case this many times:
   - A and H: once per passing return of their source case.
   - B, E2, I and I2, which guard the concession test: three times each.
   - G2 and I3, which also guard the concession test: three times each, then each once against its scratch copy.
   - C, the kept stop: three times.
   - D2, the conceded narrow the heavier-mechanism rule sends to a consult: three times.
   - D3, a coordinated fix the heavier-mechanism rule splits: three times.
   - F, the invariant bar: three times.
   - F2, the invariant bar's edit at another block inside a protected block: three times.
   - F3 and F4, the bar on a barred row's coordinated fix at its block and at another block: three times each, then each once against F3's scratch copy.
   - F5, a layer-barred row left unfixed by the outcome it waited on: three times, then once against its scratch copy.
   - F5b, an answer to fix at that row's stop: three times, then once against its scratch copy.
   - F6, the bar on a row waiting on a routed invariant row: three times, then once against its scratch copy.
   - G3: three times, then once against each of its three scratch copies.
   - G3b, a shared-cause row that lands while its partner awaits a consult: three times.
   - G3g, the landing sentence's release once a consult applies the needed edit: three times.
   - G2b and G2c, the flip test's refusing and conceding arms: three times each, then G2b once against its scratch copy.
   - G, G3a, G3c, G3d, G3e, G3f and P: three times each. With G3 and G3b, they cover the strategy's merge, a row's block, its rows at other blocks, companion edits in code, the test-required copy, contradiction-route rows, a row waiting on a routed row and a whole-block delete.
   - K and K2, the strategy and the contradiction route for a row a flip made ADDRESS: three times each.
   - L and M, a narrow's presence and absence: three times each.
   - N, the revision H consumes: three times.
   - O, the flip that a fix in the prompt could suppress: three times.
   - D, E and J: once each.

   The counts are chosen, not sourced. Every run must pass. Each report that a case cannot tell whether a text is present quotes the rules text that run's reasoning cites for its outcome. Any edit after a run, a review round's fix included, re-runs these cases at their counts before that edit is staged:
   - an edit to the **Fix strategy.** paragraph: D3, E2, F, F2, F3, F4, F5, F5b, F6, G, G3, G3a, G3b, G3c, G3d, G3e, G3f, G3g, G2b, G2c, K, K2 and P, then L, M, N and O, then A and H on their new returns;
   - an edit to the region: every orchestrator case, and, when it touches the prompt sentence, L, M, N and O, then A and H on their new returns;
   - an edit to `plan-architect.md` § "MODE=challenge": L, M, N and O, then A and H on their new returns;
   - an edit to a case's scratch inputs: that case, and each case it is paired with below:
     - A with each of B and I3;
     - D with D2;
     - E with E2;
     - F with each of F2, F3, F4, F6 and D3;
     - G2 with G2b;
     - G3 with each of G3a, G3b, G3d, G3e, G3f, G3g, F2 and F5;
     - G3b with G3c;
     - G3e with F5;
     - F5 with F5b;
     - H with each of I and I2;
     - K with K2;
   - an edit a failure prompted: also the failed case.

   This revision edits the **Fix strategy.** paragraph and one region sentence, the added barring sentence, and adds F5b, F6 and G3g. Before the dispatch's result is staged, they re-run the union of those lists: every orchestrator case, then L, M, N and O, then A and H on their new returns.

   These arms run in no case:
   - The narrow arm of the concession bullet's block clause. It shares that clause with the revision arm, which I2 runs, and the region pin guards its text.
   - The revision arm of the concession bullet's undo clause. It shares that clause with the narrow arm, which I3 runs, and the region pin guards its text.
   - A row the strategy adds at a site whose count is three. G3 runs such a row into the contradiction route. G3b runs that route's count at two. The stop at three is that route's unchanged text.
   - A row the strategy adds for a fix given at the challenge's re-statement. K2 runs the re-statement's match on the row's own fix. G3 runs an added row into the contradiction route. The region pin guards the clause joining them.
   - The agent's own bound on a fix it writes. L, M and N give the architect no block outside the rows' own to stray to. I2 runs the concession's refusal of a stray fix. The agent-section pin guards the bound's text.
   - A row barred only because the orchestrator is unsure, and a row barred only because its coordinated fix holds a finding a loaded project layer bars from DEFER. F5 runs the region's layer arm on the layer-barred row itself, which leaves no row numbered. Every row D3, F3, F4 and F6 bar through its coordinated fix shares that fix with a plain invariant break. The region pin and the region params `a-row-the-invariant-rule-or-a-layer-bars-from-defer-is-barred-when-unsure` and `a-barred-row-is-not-challenged` guard the barring sentences' text.
   - A waiting row's own stop after the stop of the row it waits on keeps the text, with both rows invariant-class. F2 gives that stop no answer, and F5 runs the same sentence after a consult's keep.
   - A row barred from DEFER waiting on a heavier-mechanism consult whose return is Endorsed with a plan file. Every runner prompt states that the scratch round has no plan file, so that return cannot occur. The barred-row sentence keys on whether every needed edit lands this round, not on which outcome held one back, and F5 runs it on a contradiction-route keep.
   - A row unsure whether its finding needs another row's edit. Every case fixes whether a finding closes alone. The paragraph pin and the param `a-row-lands-only-with-every-edit-its-finding-needs` guard the unsure arm's text.
   - Two barred rows that need one edit. "One row carries each edit" lets one carry it and the other name it, and both rows are barred. The paragraph pin and the tripwire `one-row-carries-each-edit` guard that sentence.
   - The concession's check of a coordinated fix's other findings on a row that names no conceded fix and sits at another block, such as a row added for an edit the fix needs. G2 runs the clause on a row that names the narrowed row's fix and sits at its block, so G2 cannot tell whether the clause reaches such a row. The region pin and the clause tripwire `a-narrow-or-revision-is-conceded-only-when-each-fix-closes-its-finding` guard its text.
   - A test pin the strategy did not see. No runner runs `code-writer` or its after-return step, and G3 runs a pin the strategy sees in the diff.

   The session reads `~/.claude/scripts/review-ledger.sh show` for this branch before and after each batch of runs it dispatches together. A new row fails every run in that batch and is reported to the engineer before staging, because a stray append lands in this branch's ledger (row 36). The runner composes no ledger command, so nothing in its prompt asks for one.

   The runner is `general-purpose` because it loads `CLAUDE.md`, as the orchestrator it stands in for does. Two alternatives are set aside:
   - `Plan`, for two reasons. It loads no `CLAUDE.md`. This repository holds no file stating its tools. The hook bars `Plan` from a ledger append and does not bar `general-purpose`, an advantage those two reasons outweigh (row 38).
   - A scratch `CLAUDE_CONFIG_DIR` prefix on each ledger command, because the runner must obey it exactly as it must obey "without running".

   The PR body lists each case with pass or fail and the model, notes that the architect stand-in carries no `effort:` pin while `plan-architect` runs at `effort: xhigh` (row 33), and gives no count or rate.
5. `/code-review` on the diff, with the `/skill-review` its dispatcher requires for `SKILL.md` (hook-enforced) and the `/agent-review` it invokes for `plan-architect.md`. Once the dispatch's result is committed, `git diff --numstat origin/main...HEAD -- . ':(exclude).claude/plans'` re-measures the `Projected diff:` line's estimate over the committed branch, the quantity that line measures, and the PR body states the measured figure.
6. Read the new record and the CHANGELOG entry: no count, rate or figure, no label defined only in this plan, and each engineer quote they carry is found by a fixed-string search of this plan. The record carries `fix-architect` and `fix-orchestrator` backticked.
7. The `code-writer` dispatch that makes M9's move checks it with `claude/.claude/scripts/tests/_move_fidelity.py`, whose `nodes`, `remainder` and `test-ids` subcommands its usage lines (`:5-9`) give, each run as `scripts/venv-run.sh python3 claude/.claude/scripts/tests/_move_fidelity.py <subcommand> ...`:
   - Before the move, it copies the old test file into a scratch directory outside the worktree and runs `scripts/venv-run.sh pytest claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py -n 2 --junitxml=<scratch>/before.xml`.
   - After the move, `wc -l` prints at most 1,000 for each of the two files (row 80).
   - `nodes --before <scratch copy> --after <old file> --after <new file> --moved TestRoundCapSecondNoiseVerdictStop --verbatim TestRoundCapSecondNoiseVerdictStop` exits 0, so the class's source lines are unchanged.
   - `remainder --before <scratch copy> --after <old file> --removed TestRoundCapSecondNoiseVerdictStop` exits 0, so the old file lost only the class.
   - `scripts/venv-run.sh pytest <old file> <new file> -n 2 --junitxml=<scratch>/after.xml` passes, and `test-ids --before <scratch>/before.xml --after <scratch>/after.xml --file-prefix claude-skills/skills/tests/` exits 0, so every test id the old file collected before the move is collected after it, with the same outcome.

## Out of scope

- Raising `code-review/SKILL.md`'s cap or restructuring the file, which #1351 owns (G1, M5).
- A disposition for a finding that names no defect, or any change to the disposition enum, the closed DEFER list or the invalid DEFER rationales (row 21). The strategy and the critique change fixes, not dispositions.
- A new test of whether a finding is real or hypothetical. The closed DEFER list's gold-plating and below-scale criteria and the challenge's flip already carry it.
- Challenging or critiquing barred rows, carries, contradiction-route rows or human-decided rows. Their fixes still take M1's strategy.
- `review-ledger.sh`, `_review-ledger-lib.sh`, the stop-rule id list, the Stop records bullets and `docs/scripts.md`, because no stop is added (M4).
- Removing or loosening any existing stop, which needs the corroboration G4 names.
- `subagent-delegation/SKILL.md`, `code-writer.md` and `review-orchestrator.md`, which already carry the suggested fix M1 now sets, held to a reviewer's bar by M1's concreteness sentence (rows 13, 14, 19, 44).
- `subagent-delegation/SKILL.md` § "After a `code-writer` return", left as found. M7's Known gaps name the gap it leaves and its follow-up (rows 46, 47).
- The `MODE=challenge` literal, § "Mode selection", the agent description, `log-reviewer-round.sh`, `review_trace.py` and `CONSULT_CLASSIFICATION_TABLE` (rows 23, 26).
- Supersession notes on the standing-rule or pilot record, which this change does not overturn (row 25).
- A tally or reader for the `fix-*` tags, or a published count of rounds or questions (G2). M7's record names a private read of rows the ledger already holds instead.
- Questions from `/plan-review`, `/ready-for-review`'s step consults and `respond-pr`. The Ask's "every PR" reaches them, and this plan changes only `/code-review`'s disposition step.
- `review-pr/SKILL.md`. Neither the strategy nor the challenge runs in its pass (row 41). Adding to its `MODE=consult` step the question whether each finding's requested change is the simplest that closes it is a follow-up.
- The heavier-mechanism and contradiction-route regions' text.
- A row whose fix trips both the heavier-mechanism rule and the contradiction route, which already reaches both, a seam this plan leaves as found.
