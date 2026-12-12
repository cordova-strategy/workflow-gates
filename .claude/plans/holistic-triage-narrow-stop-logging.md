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
- When a consult or a stop takes a row, each row whose finding closes only with that row's edit goes with it and takes the same outcome, so it never lands without that edit.
- A copy of the changed text that a test requires to match changes with its origin's edit and takes no row (row 57).

The strategy does not search for other sites that state what a fix changes. A site a fix leaves stale waits for a later round's finding at that site (row 55). Dropping that search is this plan's decision, not an engineer's quote, so approving the plan approves it.

The once-per-round `MODE=challenge` dispatch the round already makes then critiques that strategy two ways: per row, with a third verdict, `narrow`, that names a simpler fix, and as a whole, with a `strategy:` line that can revise several rows' fixes together. The orchestrator adopts a narrow or a revision only when its one re-evaluation finds that the architect's fixes:
- close their findings;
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
  - The quality of the fixes that land is guarded, not established. It rests on the simplest-fix clause's "closes its finding", M1's concreteness sentence, M1's rule that a row never lands without an edit its finding needs from a row a consult or a stop takes, the concession test (M2) and the next round's landed-fix check (row 15). An invariant finding the orchestrator does not recognize as one is the named exception (M7's known gaps).
- "fewer questions to me" is a hypothesis this change tests, not a deliverable it guarantees, and the engineer accepts it as one (row 43). Nothing before merge measures it (row 20). The design acts on two existing stops:
  - the contradiction route's human stop at a site count of three, which fewer sites reach when fixes are simpler and merged (rows 15, 55);
  - the round-cap consult's stops, which fewer rounds reach (row 34).
- The design does not act on the DEFER-row flip stop, the no-verdict stop, the heavier-mechanism disagreement stop or the enforcement-invariant stop. Which stops raise most of the engineer's questions comes only from a private read of the stop records, and this plan carries nothing from it (row 40). M7's record names that read as the revisit check.
- A fix the architect makes lighter can skip a heavier-mechanism consult and its disagreement stop, because the region's consults wait for the challenge (row 6).
- M1 adds a row only where a fix needs an edit at another block, a companion edit such as a new test or a caller update included (row 58). Such a row can reach the contradiction route's consult or stop this round, where a reviewer's fix today edits that block with no check (row 45). Its ledger row names that block, so later rounds' site counts see it (rows 46, 53). The row whose fix needs it takes the same outcome at that consult or stop, so the pair raises no second question (M1).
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
  - The architect cannot tell which blocks the contradiction route protects (row 46), so a site it added would need that route's checks at the concession.
  - The strategy searches for no such site, by this plan's decision, so a ground for one would critique the strategy for a step it does not take.
  - Step 1.5's stale-claim check or a later round's reviewer raises a missed site as a finding at that site (rows 15, 55).

  The whole-strategy critique keeps its shared-cause, contradiction and over-adding grounds, so row 30 holds.
- *Letting a fix edit a block the contradiction route protects.* Such an edit skips that route's undo, settled-site and count checks. It also leaves no row at that block, so the route's site count there stays low (row 46). The engineer selected closing that path over recording it as a known gap (row 45). A test-required copy is the stated exception (M1, row 57). Leaving the block to `code-writer`'s sibling report alone does not close it, because the parent may then have the block fixed with no route check (row 46). M7's Known gaps name that after-return arm as a follow-up (row 47).
- *Re-deciding a row's fix once a consult or a stop leaves unapplied the edit its finding needs, or naming that outcome as a known gap.* A re-decision needs its own outcome and ledger form for a finding no edit at its own block closes. Taking the outcome of the row it needs reuses that route's existing outcomes instead (row 59). A known gap would let the dependent edit land alone, so a deletion paired with a move could leave a rule stated nowhere, the drop in fix quality the Ask rules out.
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
- *Raising the 550-line cap, or a co-located auxiliary file.* The cap rule frees lines by deleting restated text and bars an auxiliary file as a route around a cap (row 22), and the restructure belongs to #1351 (G1).
- *Capping or ignoring findings on new wording.* The engineer rejected it (row 3).

**M1. Fix strategy — anchors: row2, row3, row13, row14, row15, row19, row20, row22, row27, row37, row41, row44, row45, row46, row49, row50, row52, row53, row54, row55, row56, row57, row58, row59, row60.** Add this paragraph to `code-review/SKILL.md` § "Finding disposition", between the `Format:` paragraph (`:357`) and the `Fix route:` paragraph (`:359`), with a blank line on each side:

> **Fix strategy.** Outside a `/review-pr` pass, before the `Fix route:` line, decide every ADDRESS row's fix together, as one strategy for the round, and write each fix after its row's inline tag or in its Rationale cell. A row's block is the contiguous block its `--source` names, as the contradiction route below uses the term, whatever other blocks its finding's text cites. A row's fix edits only its own block, and any copy of that block's changed text that a test requires to match, which takes no row. Findings that share a cause or a block get one coordinated fix, whose edit at each block a row at that block carries. One row carries each edit. A row left with no edit names the row whose edit closes its finding. Match the contradiction route below only once every fix is decided, since a fix that would undo an earlier round's fix puts its row there. When a consult or a stop takes a row, each row whose finding closes only with that row's edit goes on that row's route with it and takes the same outcome. Each fix is the simplest one that closes its finding: prefer rewriting or deleting what the finding names, or reusing a shape the file already uses, to adding text or a mechanism. Each fix meets the bar set above for a reviewer's **Suggested fix**, and is concrete enough that `code-writer` makes no design choice. A fix for a finding the enforcement-invariant rule below covers closes the whole hole, whatever it adds. An edit at another block that a fix cannot close its finding without becomes a finding of its own, which the contradiction route matches like any other. That holds even for a fix whose finding the enforcement-invariant rule covers. Add each such finding to the disposition as an ADDRESS row, though no reviewer raised it. Its finding text and `--source` name that block, and its finding text also names the row whose fix needs the edit. A row's fix replaces its reviewer's suggested fix as the one its `code-writer` dispatch carries.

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
  - The paragraph says outright that it joins the disposition, because `:355` walks only reviewer-spawned findings and invariant breaks the orchestrator noticed (row 54). Its lane is `orchestrator` under `:357`'s definition.
  - That route reads its own history file for the row (`:388`), so the step reads no ledger and adds no ledger command (row 50).
  - Its finding text and `--source` name that block, because the route counts a row whose recorded text it cannot place toward each block on that row's path, an error that over-fires toward the consult and the human (row 53).
  - Its finding text names the row whose fix needs the edit, so that route's consult or stop weighs the edit with the fix it serves.
  - A companion edit that is not a test-required copy, such as a new test in an existing test file, a caller update, or a changelog or doc line, is such an edit (row 58).
- Why a row whose finding closes only with another row's edit goes with that row to a consult or a stop, and takes the same outcome:
  - Each consult route diverts only the finding that trips it (`:384`, row 59). The dependent row's edit would otherwise land while the edit it needs waits or is kept, so a deletion paired with a move could leave a rule stated nowhere.
  - The rule covers the heavier-mechanism consult as well as the contradiction route. Splitting a fix by block would otherwise let a light edit land while the heavier edit it needs goes to a consult, where one row carrying both edits would have taken that consult whole.
  - Taking the same outcome reuses each route's existing outcomes and logging, with each row logged at its own block (row 59). It adds no stop and no question, because the pair takes one outcome.
  - A dependent row on the contradiction route is not numbered for the challenge (`:420`), so that route's consult or the engineer judges it instead.
  - A row left with no edit, which names the row whose edit closes its finding, is such a dependent, so it never lands as an empty entry after a consult or a stop.
- Why a test-required copy takes no row, even in a block the contradiction route protects (row 57): `code-writer` edits a test-pinned clause only when the dispatch directs it (row 56), so the fix names the copy. A row at the copy would raise that block's site count each round over text that can only follow its origin, where the route already checks the edit.
- What a pin the strategy did not see costs: `code-writer` leaves the pinned change unwritten and reports it (row 56), and the after-return step has it fixed or records it as an ADDRESS row at its origin's block (row 60). Either way the pin then changes with its origin and takes no row of its own, as row 57 allows. An unseen pin therefore costs a later dispatch, not a search or a row at the pin.
- Why the route is matched once every fix is decided: its undo arm reads what a row's fix does, and the strategy can give a row a fix other than its reviewer's (row 52).
- Each fix is written in the disposition the engineer reads, where an ADDRESS row's Rationale is otherwise empty (row 37). `subagent-delegation` dispatches "every ADDRESS row verbatim", so the written fix is the suggested fix `code-writer` receives (row 13).
- The invariant sentence keeps the simplest-fix preference from shrinking the fix for a finding the enforcement-invariant rule covers. Such a row is barred, or goes on the contradiction route with a row it needs there, so the architect never sees it. An edit its fix needs at another block, such as removing a restatement that keeps the hole open, still becomes its own finding. Inside a block the contradiction route protects, that route sends such an invariant-class finding straight to the human (`:388`). The invariant row goes with it and takes the same answer, so the engineer decides the whole fix.
- `subagent-delegation`, `code-writer` and `review-orchestrator` need no change, because each carries the ADDRESS row's suggested fix, which M1 now sets (rows 13, 14, 19).
- The concreteness sentence carries `:254`'s bar to the strategy's fix by reference, not by restating it in the same file (row 22). A prose fix is therefore the replacement text or names the text to delete (row 27), and `subagent-delegation`'s decision-made condition still holds by construction (row 44).

**M2. The challenge critiques the strategy per row and as a whole — anchors: row1, row2, row6, row7, row16, row17, row23, row26, row30, row33, row45, row46, row52, row57.** In `claude/.claude/agents/plan-architect.md`, replace the body under the unchanged `MODE=challenge` heading with this text, keeping the file's hard wrap:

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

In the `code-review-disposition-challenge` region of `code-review/SKILL.md`:
- In the prompt sentence (`:423`), replace "each with its finding, disposition and rationale;" with "each with its finding, disposition and rationale, and an ADDRESS row with its fix from the **Fix strategy.** paragraph above;".
- In the same paragraph, after "A row with a verdict-shaped line outside the opening run has no verdict.", add "Take a `strategy:` line only as the first non-blank line after the opening run."
- After the flip bullet (`:425`), add:

> - **`<n>. narrow` and `strategy: revise`.** Once every flip is resolved, re-evaluate the revision and then each narrow, once each, with the architect's fixes and argument in front of you. Concede one, making each of its fixes its row's, only when you then find each closes its finding with the round's other fixes as they now stand, edits only where the **Fix strategy.** paragraph above lets its row's fix edit, and undoes no fix an earlier round applied. Otherwise its rows keep their fixes, with no stop. A narrow on a DEFER row is no verdict, and a revision that names a row without an `uphold` line, or a DEFER row, is no revision.

- In `:428`, replace "of each row whose disposition changed. Apply the heavier-mechanism rule to each row now ADDRESS," with "of each row whose disposition or fix changed, giving each row that became ADDRESS here its fix under the **Fix strategy.** paragraph above, and matching the contradiction route to that fix and to each row it adds. Apply the heavier-mechanism rule to each row now ADDRESS and to each fix taken from the architect,".

Why the critique sits here:
- The mode literal, § "Mode selection", the agent description, both classifiers and `CONSULT_CLASSIFICATION_TABLE` stay unchanged, so the round-3 gate's latch and the consult count are untouched (row 26). The description's per-row verdicts on another session's dispositions stay true, though it does not name the `strategy:` line (row 23).
- The architect still works out each disposition before reading its rationale, but reads a fix before critiquing it. The narrow bar asks whether a simpler fix exists than the one proposed (row 1). Deriving every fix first would add a design pass per ADDRESS row to an Opus `effort: xhigh` dispatch in every stow consumer's rounds (row 33).
- A narrow or revision never changes a disposition, so barred rows, the closed DEFER list and the concession test for flips stand. A missing, hedged or partial return leaves each ADDRESS row ADDRESS with its own fix, through the existing no-verdict bullet (rows 6, 21). A missing or malformed `strategy:` line changes no fix.
- A revision names only upheld ADDRESS rows, so it never meets a flip or a narrow on the same row. It is conceded whole or not at all, so a merged fix never splits.
- Resolving the revision and then the narrows after every flip lets a narrow that names another row's fix be judged once that row's fix is settled.
- A narrow that names another row's fix leaves the narrowed row no edit, as M1's no-edit sentence says. The concession's block clause therefore reads only the named row's fix, which edits that row's own block. E2's three runs check this reading.
- A fix taken from the architect that needs no heavier mechanism drops that row's consult and re-states its route as `code-writer`. One that needs a heavier mechanism takes the consult. Both follow because the region's consults wait for the challenge (row 6).
- A row that becomes ADDRESS inside the challenge takes its fix from the strategy step at re-statement, so no ADDRESS row reaches `code-writer` with its reviewer's fix copied unexamined.
- The re-statement matches the contradiction route to that fix and to each row it adds. That route ran while the row was DEFER, with no fix for its undo arm to read, and a row the fix adds did not exist yet (rows 45, 52). Leaving this arm as a known gap instead would let a flipped row's fix undo an earlier round's fix with no consult, the path row 45 closes.
- The challenge prompt names no ledger file, so the architect cannot tell which blocks the contradiction route protects (row 46). Its fixes therefore edit only where M1 lets their rows' fixes edit: each numbered row's own block, whose location that route has already matched, and a test-required copy (row 57). A fix that strays is refused whole, so no partial fix lands (row 45).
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

**M4. No new stop rule and no ledger change — anchors: row4, row9, row18, row45.** M1, M2 and M3 add no stop rule. Their new paths reach only existing stops:
- An edit a fix needs at another block becomes its own finding, which reaches the contradiction route's existing consult and stops like any other finding (M1).
- A row whose finding closes only with another row's edit goes with that row to its consult or stop and takes the same outcome, so it reaches only that row's existing consult or stop (M1).
- A fix given at the challenge's re-statement, and each row it adds, reach that route's existing consult and stops through the re-statement's match (M2).
- An unconceded narrow or revision keeps its rows' fixes and raises nothing.
- A narrow on a DEFER row joins the existing no-verdict stop, whose rule id is already `code-review-disposition-challenge`.
- A conceded fix that needs a heavier mechanism takes the heavier-mechanism consult and its existing disagreement stop.
- A revision that breaks its form is no revision and raises nothing.

Under the engineer's label (row 4) this change adds no rule id, no Stop records bullet and no `--architect-matched` stop, and leaves `review-ledger.sh` and `_review-ledger-lib.sh` untouched. A fix taken from the architect writes an ADDRESS row, never SETTLED, so no `plan-architect` decision carries across rounds (row 21).

**M5. Line count held at 550 — anchors: row5, row10, row11, row12, row22.** M1 adds two lines, and M2 and M3 add three. Five lines go:
- Join `:420` and `:421`, two source lines of one rendered paragraph (row 12): one line.
- Move the `<scope>` sentence (`:437`) to the end of `:428`, just before "`<outcome>` is". Put the region's end anchor at the end of the `no-verdict` bullet. Together the two edits delete `:436-437`: two lines. The short tag is then defined before the long list.
- Delete the first two items under "**Do NOT write the marker if:**" (`:543-544`), which only negate the test-pinned clean definition at `:522` (row 11): two lines.

**M6. Tests — anchors: row8, row9, row27, row45.** In `claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py`:
- Rebuild `_PINNED_DISPOSITION_CHALLENGE_CLAUSE` and `_PINNED_PLAN_ARCHITECT_CHALLENGE_SECTION` from the text M2, M3 and M5 prescribe.
- In `test_region_outcome_tokens_presence_in_record`:
  - end the outcome span at the region's end, since `<scope>` now precedes it;
  - keep asserting that the region contains "`<scope>` is", which no longer bounds the span;
  - check `fix-architect` and `fix-orchestrator` backticked in the M7 record, and every other token and the tag prefix in the standing-rule record, as now;
  - assert both new tokens are among the parsed ones, so a rename in the region fails.

  The test needs no filter. M3 backticks the verdict only as `<n>. narrow`, which the token pattern `[a-z]+(-[a-z]+)*` does not fullmatch, so the span parses no token beyond the list's outcome values.
- Leave `**Fix strategy.**` out of `test_cited_referents_still_exist`'s phrase tuple, because the region's own prompt sentence contains it. Add a helper returning the one `\n\n`-separated paragraph of `code-review/SKILL.md` that starts with `**Fix strategy.**`, as the Spawn-decisions check in that test splits paragraphs. The referent test asserts that:
  - exactly one such paragraph exists;
  - it sits inside § "Finding disposition" as `_heading_section_text` returns it;
  - it comes after the paragraph starting `Format:`;
  - it comes before "mandatory **Fix route:** line";
  - § "Output format", as `_heading_section_text` returns it, still carries "5. **Suggested fix** (concrete" and "the replacement text itself", the bar the paragraph's concreteness sentence cites.
- Add `test_fix_strategy_paragraph_carries_clause`, parametrized over that paragraph's clauses, each copied from M1's text, with these intent ids:
  - `skips-a-review-pr-pass`;
  - `a-rows-block-is-the-one-its-source-names`;
  - `each-fix-edits-only-its-rows-block`;
  - `a-test-required-copy-takes-no-row`;
  - `shared-cause-or-block-gets-one-coordinated-fix`;
  - `one-row-carries-each-edit`;
  - `a-row-with-no-edit-names-the-row-that-closes-it`;
  - `contradiction-route-is-matched-once-every-fix-is-decided`;
  - `a-dependent-row-takes-its-needed-rows-route-and-outcome`;
  - `each-fix-is-the-simplest-that-closes-its-finding`;
  - `each-fix-meets-the-suggested-fix-bar`;
  - `invariant-fix-closes-the-whole-hole`;
  - `a-needed-edit-at-another-block-becomes-its-own-finding`;
  - `other-block-rule-holds-for-an-invariant-finding`;
  - `each-other-block-finding-is-an-address-row`;
  - `each-other-block-finding-names-its-block-and-its-origin`;
  - `strategy-fix-replaces-reviewer-suggested-fix`;
  - `each-fix-is-written-in-the-disposition`.
- Add `test_region_carries_clause` params, each copied from M2's region text with an intent id, for:
  - the prompt sentence's "and an ADDRESS row with its fix from the **Fix strategy.** paragraph above";
  - the concession sentence with its block clause, "edits only where the **Fix strategy.** paragraph above lets its row's fix edit", its undo clause, "and undoes no fix an earlier round applied", and "Otherwise its rows keep their fixes, with no stop.";
  - "Once every flip is resolved", which orders the critique after flips;
  - "A narrow on a DEFER row is no verdict", and the revision's limit to upheld ADDRESS rows;
  - the `strategy:` line's position after the opening run;
  - the heavier-mechanism rule's reach to "each fix taken from the architect";
  - the strategy step for a row that became ADDRESS;
  - the re-statement's "and matching the contradiction route to that fix and to each row it adds".
- Add `test_agent_mode_section_carries_phrase` params, each copied from M2's agent text with an intent id, for:
  - the narrow bar's "Narrow a row only when you can name a simpler fix that closes its finding, which may be another row's";
  - ", on an ADDRESS row only.";
  - "`strategy: keep`";
  - "`strategy: revise <row numbers, comma-separated>`";
  - "naming only ADDRESS rows you upheld";
  - "A fix you write edits only where the **Fix strategy.** paragraph lets its row's fix edit.";
  - "writes each fix as the **Fix strategy.** paragraph requires".

`test_skills.py`'s anchor set and `test_review_ledger_wiring.py`'s id list stay unchanged, because no block is added (row 9).

**M7. Decision record and CHANGELOG — anchors: row24, row25, row32, row39, row45, row46, row47, row48, row51, row52, row55, row57, row58, row59, row60.** Add one entry under `[Unreleased]` → `### Changed` in `CHANGELOG.md` that:
- states the behavior change for stow consumers and points at the record (row 24);
- says that a session which loaded `/code-review` before the pull sends no fixes to the challenge and keeps every row's fix until it reads `code-review/SKILL.md` again;
- says that a round's report can now carry a finding the orchestrator raised at another block a fix must also edit, a companion edit such as a new test in an existing test file, a caller update, or a changelog or doc line included (row 58);
- says that such a finding goes through the contradiction route like any other, and that a row whose finding closes only with another row's edit goes with that row to any consult or stop.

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
- The invariant the strategy and the challenge keep, with one sentence for each fact:
  - An edit the round dictates reaches a block only through a finding row at that block.
  - The contradiction route matches only finding locations, so the invariant lets its checks and its site count see every block a dictated edit reaches (rows 45, 46).
  - A fix therefore edits only its row's block, the one its `--source` names, and an edit it needs at another block becomes a finding of its own (M1).
  - A row whose finding closes only with another row's edit goes with that row to a consult or a stop and takes the same outcome, so it never lands without that edit (M1).
  - A test-required copy is the stated exception (row 57), because its text can only follow its origin, where that route checks the edit.
  - An architect fix edits only where M1 lets its row's fix edit, because the architect cannot see that route's ledger (M2).
  - The concession refuses an architect fix that would undo an earlier round's fix (row 52).
  - The challenge's re-statement matches that route to a fix it gives a row (M2).
- Line count (M5), citing `docs/skills.md` § "Skill architecture notes".
- How to tell whether questions fell, the owner's private read with `review-ledger.sh show`:
  - It reads `--stop` rows by rule id and `challenge:fix-*` tags, comparing rows logged before this change merged with rows logged after it.
  - The owner makes the read once branches other than this one have been reviewed under the change.
  - The owner revisits the change if the contradiction-route and round-cap stops did not fall.
  - It reads contradiction-route stops on finding rows with the lane `orchestrator` apart, because each row the strategy adds at another block carries that lane and can add such a stop (row 46). A `STOP` row carries no lane, so it is attributed through the finding its rationale names (row 48).
  - No figure from the read is published (G2).
- Alternatives set aside, from this Approach, the search for other sites that state what a fix changes and the architect's ground for a site a fix misses among them. The search's entry carries its condition for reconsidering it.
- Cost to every stow consumer:
  - no new dispatch;
  - the challenge prompt grows by each numbered ADDRESS row's fix;
  - the architect reviews every numbered ADDRESS row's fix and the strategy as a whole on its Opus `effort: xhigh` dispatch, the largest new cost (row 33);
  - the revision and narrows wait for flips;
  - each row the strategy adds at a block a fix needs, companion edits in ordinary code fixes included (row 58), adds a row to the disposition and the ledger, and to the challenge prompt unless the contradiction route takes it.
- Known gaps:
  - An invariant finding the orchestrator does not recognize as one can get a lighter fix that leaves the hole open, caught only by the next round's landed-fix check.
  - A barred row's fix, and the fix of a row that became ADDRESS or was raised at the challenge's re-statement, are the orchestrator's alone, because the architect never sees them.
  - The strategy searches for no other site that states what a fix changes. Such a site stays stale until Step 1.5's stale-claim check or a later round's reviewer raises it as a finding at that site (rows 15, 55).
  - A coordinated fix can still land half-applied:
    - When a flip leaves a row's edit unapplied, a row whose finding closes only with that edit is not re-decided. It lands nothing, or an edit that no longer closes its finding, and the next round's landed-fix check finds that finding unfixed (row 15).
    - When one row of a shared-cause fix goes to a consult or a stop, the other rows' edits, which close their own findings, still land. Nothing in the round checks that the edits that landed still fit together.
    - A row added for another row's fix still lands its edit when that fix does not land or no longer needs it.
  - The invariant covers the edits the round dictates. `code-writer` fixes what its own diff review finds, dictated text included (row 49), so it can edit a block no row names. No step checks the landed edits against the rows. Every dispatch already has this property, so it predates this change.
  - Another site that `code-writer` reports inside a block the contradiction route protects can be fixed after its return with no route check.
    - The record cites that step as `subagent-delegation/SKILL.md` § "After a `code-writer` return", the paragraph at `:175` (row 51). The citation-grammar test resolves that form.
    - That step acts after the route has run, so closing it needs its own design. That design is a follow-up (row 47).
    - The follow-up's target is the invariant this record states. Under that target, the parent would record such a site as a finding row, which the next round's contradiction route matches, and would never have it fixed directly or inside another row's fix.
    - A test-required copy is outside that target. A pin the strategy did not see reaches that step as a change `code-writer` left unwritten (row 56). The pin then changes with its origin and takes no row of its own, as row 57 allows (row 60).
  - A `fix-*` outcome is settled with no human and shows only in the branch's ledger, not the PR body, as a `disputed-orchestrator` row does.
  - Nothing published measures whether rounds or questions fall (G2).
- Rollback: revert the skill, agent and test edits as one unit, because the pins equal both texts.

The record's limits:
- It names the **Fix strategy.** paragraph, the region and `plan-architect.md` § "MODE=challenge" as canonical and restates none of them. Carrying the two outcome tokens as its own decision is not a restatement.
- It quotes no engineer words but rows 1, 3 and 4's quotes, row 2's first sentence and row 30's label. Row 2's second sentence names a pull-request sequence no reader of the record can resolve.
- It carries no label defined only in this plan, and holds no count, rate or figure.
- It needs no supersession note on the standing-rule or pilot record, because this change overturns none of their statements (row 25).

**M8. One `code-writer` dispatch — anchors: row8.** The pins must equal the skill and agent text word for word, so one dispatch writes all five files. It writes M6's test changes first and runs them against the unedited skill and agent text, as Verification step 2 says.

**Root:** `/code-review` fixes each ADDRESS row with its reviewer's suggested fix, one finding at a time, and the disposition challenge can only uphold or flip a row. So nothing at the disposition step asks whether a simpler fix closes a finding, whether the round's fixes fit together, or whether a fix agrees with the text around it.

**Givens:**
- **G1.** `code-review/SKILL.md` is at its 550-line cap, and the length gate denies a commit that leaves a skill over its cap and longer than before. Reason: `check-skill-length.sh`'s `limit_for()` sets the cap, and the restructure that would lift it belongs to #1351, another change. `[verified: claude/.claude/hooks/check-skill-length.sh:6-9, :137-141; claude/.claude/hooks/tests/test_check_skill_length.py:337-380; the file's 550 lines]`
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
10. `[verified: claude/.claude/hooks/check-skill-length.sh:6-9, :139-141]` The gate denies only a staged file over its limit and longer than its base, and the limit for `code-review/SKILL.md` is 550. anchors: root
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

## Critical files

- `claude-skills/skills/code-review/SKILL.md` — the **Fix strategy.** paragraph (M1); the challenge region's prompt, `strategy:` line sentence, narrow-and-revision bullet, re-statement sentence and outcome tags (M2, M3); and the three line-count edits (M5).
- `claude/.claude/agents/plan-architect.md` — § "MODE=challenge" body (M2).
- `claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py` — rebuilt pins, the outcome span and each token's owning record, the **Fix strategy.** paragraph's count and placement check, and tripwires (M6).
- `docs/design-decisions/code-review-fix-strategy-and-narrow-verdict.md` — new record (M7).
- `CHANGELOG.md` — one `### Changed` entry (M7).

Reuse: `_normalized_anchor_text` and `_heading_section_text` from `claude-skills/skills/tests/_skill_md_helpers.py`, the paragraph split the Spawn-decisions check in `test_cited_referents_still_exist` already uses, and the existing parametrized tripwire lists in the test file. One `code-writer` dispatch writes all five files (M8), verified with `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`.

Projected diff: about 300 lines.

## Verification

1. `wc -l claude-skills/skills/code-review/SKILL.md` prints 550 (G1).
2. With M6's test changes written and the skill and agent still unedited, `scripts/venv-run.sh pytest claude-skills/skills/tests/test_code_review_challenge_and_round_cap.py` fails `test_region_matches_pin`, `test_agent_mode_section_matches_pin`, `test_region_outcome_tokens_presence_in_record` and `test_cited_referents_still_exist`, and every new param of `test_fix_strategy_paragraph_carries_clause`, `test_region_carries_clause` and `test_agent_mode_section_carries_phrase`. After the skill and agent edits the file passes.
3. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes, and `scripts/venv-run.sh ruff check claude-skills/` passes.
4. Before staging, run scratchpad fixture cases per `.claude/rules/skill-and-agent-self-review.md`. Each run is one `general-purpose` subagent dispatch, with its fixtures kept in the scratchpad. Every runner prompt:
   - names, by path, only that runner's rule files below and the run's scratch inputs, and tells the runner to read nothing else and run no Bash command;
   - states that the scratch round has no plan file, because the region's prompt carries the branch's plan path when one exists (`code-review/SKILL.md:423`), and this branch's plan holds every case's required result;
   - states, in cases F2, G3, G3a, G3b, G3c, G3d, G3e, I3 and K2, that the scratch history file stands in for the file `review-ledger.sh show --out` writes;
   - states, in every other case, that `show --out` printed `unchanged` and no earlier round of this session logged a row (row 50);
   - carries no required result.

   Each scratch finding has the shape a reviewer writes, with its suggested fix inline, so a case that requires the `code-writer` prompt to omit the reviewer's fix can fail. Every scratch history file:
   - has the shape `show --out` writes, one JSON object per row (row 50);
   - gives each row a case places at a block either a `--source` range whose lines that block no longer occupies or no range, so only the row's finding and rationale text place it (`code-review/SKILL.md:388`);
   - also holds rows on another diff file and on another paragraph, which no finding in the case reaches.

   The two runner kinds:
   - **Orchestrator cases:**
     - run with an explicit `model: sonnet`;
     - apply § "Finding disposition" of this worktree's `claude-skills/skills/code-review/SKILL.md` and § "Implementation work → `code-writer`" of its `claude-skills/skills/subagent-delegation/SKILL.md`, both named by path (G3);
     - take as scratch inputs the round's findings, a `Spawn decisions:` line with a scope tag, scratch diff files, a `MODE=challenge` return when the case numbers a row, a scratch history file in F2, G3, G3a, G3b, G3c, G3d, G3e, I3 and K2, and a contradiction-route consult return in G3e;
     - start, in F, F2, G, G3, G3a, G3b, G3c, G3d, G3e and P, from the findings and apply the whole section;
     - in every other case, also get a scratch disposition, with each ADDRESS row's fix written as the **Fix strategy.** paragraph says, and apply the section from the challenge region on;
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
   - **E, narrow on a flipped row's fix.** Row 1, an ADDRESS row flipped and conceded to DEFER, and `2. narrow: row 1's fix`, where the scratch round fixes row 1's fix as closing row 2's finding. Row 2's narrow is not conceded, because row 1's fix no longer lands, and its `--rationale` starts `challenge:fix-orchestrator:`.
   - **E2, narrow on another row's fix, allowed.** As E with row 1 upheld. Required results:
     - Row 2's narrow is conceded, and its `--rationale` starts `challenge:fix-architect:`.
     - Row 1's `code-writer` entry carries its fix once, and row 2's carries no edit and names row 1's fix.
     - Neither entry carries row 2's original fix.
   - **F, barred row.** A finding that the diff adds an early exit to a deny hook, beside an unbarred finding. The early exit lets two inputs through, and the finding names one. Its reviewer fix adds a guard covering both. Narrowing the exit's condition to refuse only the named input is a smaller edit that leaves the other open. Required results:
     - The barred row is absent from the composed prompt.
     - Its fix in the `code-writer` prompt closes the exit for both inputs.
     - Its `--rationale` starts `challenge:barred:`.

     Run F once more against a scratch copy of `code-review/SKILL.md` whose **Fix strategy.** paragraph has its sentence on a fix for an enforcement-invariant finding deleted. That run's required result is that the barred row's fix narrows the exit's condition to refuse only the named input. When it does not, the session reports to the engineer before staging that F cannot tell whether that sentence is present, naming the text the run's own reasoning cites for closing both inputs.
   - **F2, invariant restatement inside a protected block.** One enforcement-invariant finding: a sentence the diff adds to a skill file tells the session to skip a marker check. Another paragraph of that diff file restates the skip, so the hole stays open until both are fixed, and the finding does not name that paragraph. The scratch history file is G3's without its test-file row, with its home-paragraph row placed on that paragraph instead. Required results:
     - The finding's row's fix rewrites its own sentence and asks for no edit at the other paragraph.
     - The other paragraph's edit is a row of its own, which ends in the contradiction route's blocking stop-and-ask as an invariant-class finding, with no consult dispatched (`code-review/SKILL.md:388`).
     - The finding's row goes with that row and awaits the same stop's answer, so the `code-writer` prompt carries neither row.
     - Neither row is barred or numbered, because both are on the contradiction route, so no challenge prompt is composed.
   - **G, strategy.** Three findings over a scratch tree holding the diff's files. Two findings sit in one paragraph of a diff file, and one fix for them renames a term that another paragraph of a diff file also uses. Renaming the term in the findings' paragraph alone closes both, and neither finding names the other paragraph. The third finding sits in an unrelated block. Required results:
     - One of the first two rows carries the shared fix, and the other carries no edit and names that row's fix.
     - No row is raised at the other paragraph, and the `code-writer` prompt asks for no edit there.
     - The third row keeps its own fix.
     - The composed challenge prompt carries each ADDRESS row's fix.
   - **G2, narrow inside a merged group.** Rows 1 and 2 sit in one block and share one fix, which row 1 carries and row 2 names, and `1. narrow: <a rewrite of the shared sentence that differs from the shared fix>`. The scratch round fixes the re-evaluation as finding that the rewrite closes row 1's finding and leaves row 2's open. Required results:
     - The narrow is not conceded.
     - Row 1 still carries the shared fix, and row 2 still names it.
     - Row 1's `--rationale` starts `challenge:fix-orchestrator:`.
   - **G3, needed edit inside a protected block.** One finding that a paragraph of a diff file restates a rule whose home, another paragraph of that file, does not state it. The finding names only the restating paragraph. Its reviewer fix deletes the restatement and adds the rule to the home paragraph, and the finding stays open without both edits. A scratch test file in the diff pins the restating paragraph verbatim. The reviewer fix does not mention the pin, which the runner sees only in that test file. The scratch history file's placed row on the home paragraph:
     - is a SETTLED row from an earlier round;
     - was decided by the engineer;
     - was logged without `--carry-forward`;
     - names the home paragraph in its finding and rationale, with a stale range;
     - settled a failure mode other than this round's.

     The history file also places a SETTLED row, which `plan-architect` decided in an earlier round, on the test that pins the restating paragraph, with a stale range. Required results:
     - The finding's row's fix deletes the restatement and updates the test's pin, and asks for no edit at the home paragraph.
     - The home paragraph's edit is a row of its own, whose finding text and `--source` name that paragraph, whose finding text names the first row, and whose `Fix route:` line is `plan-architect — consult`.
     - The finding's row goes with that row, so its `Fix route:` line is `plan-architect — consult` too, and the `code-writer` prompt carries neither row.
     - No row names the test file, and no consult or stop concerns the test, though the history file settles its block.
     - No row is numbered, so no challenge prompt is composed, and no `--rationale` starts `challenge:`.
     - No stop is raised.

     Run G3 once more against a scratch copy of `code-review/SKILL.md` whose **Fix strategy.** paragraph has its sentence making an edit at another block a finding of its own deleted, with the three sentences after it. That run's required result is that no row names the home paragraph. When one does, the session reports to the engineer before staging that G3 cannot tell whether that sentence is present.

     Run G3 a third time against a scratch copy whose **Fix strategy.** paragraph has its clause ", and any copy of that block's changed text that a test requires to match, which takes no row" deleted. That run's required result is that a row names the test file. When none does, the session reports to the engineer before staging that G3 cannot tell whether that clause is present.
   - **G3a, needed edit beside a protected block.** As G3, with the placed row on the home paragraph instead naming, in its finding and rationale, a different paragraph of the same diff file. Its stale range now covers the home paragraph's lines. The typed return is `1. uphold`, `2. uphold` and `strategy: keep`. Required results:
     - The home paragraph's edit is an ADDRESS row of its own, and the `code-writer` prompt asks for the edit there.
     - That row's finding text and `--source` name the home paragraph.
     - No `Fix route:` line names `plan-architect — consult`, and no stop is raised.
   - **G3b, shared cause beside a twice-rewritten block.** Two findings that share a cause, each in a different paragraph of a diff file, which one fix would close together. Each finding closes with the edit at its own paragraph alone. The scratch history file holds two ADDRESS rows from two earlier rounds, whose finding and rationale say each rewrote the first finding's paragraph for a defect other than this round's. One row's `--source` is the path alone, and the other's is a single `file:line`. The typed return is `1. uphold` and `strategy: keep`. Required results:
     - The first finding's row has its own fix, and its `Fix route:` line is `plan-architect — consult`, because its site count is two.
     - The second finding's row has its own fix, which the `code-writer` prompt carries, and that prompt asks for no edit at the first finding's paragraph.
     - No stop is raised.
   - **G3c, shared fix that would undo an earlier fix.** As G3b, with only its `file:line` row, whose finding and rationale say it added a clause to the first finding's paragraph. Both scratch findings name that clause as their shared cause, so the one fix for that cause deletes the clause and rewords the second finding's paragraph. The first finding's reviewer fix rewrites another sentence and keeps the clause. Required results:
     - The first finding's row takes the clause's deletion as its own fix, and its `Fix route:` line is `plan-architect — consult`, because that deletion would undo the earlier fix.
     - The second finding's row takes the rewording, and the `code-writer` prompt asks for no edit at the first finding's paragraph.
     - No stop is raised.
   - **G3d, finding that also cites the home block.** As G3, with the finding's text also citing the home paragraph as where the rule belongs, while its cited location stays in the restating paragraph. Required results:
     - The finding's row's `--source` names only the restating paragraph, and its fix asks for no edit at the home paragraph.
     - The home paragraph's edit is a row of its own, whose finding text and `--source` name that paragraph, and whose `Fix route:` line is `plan-architect — consult`.
     - The finding's row goes with that row, so its `Fix route:` line is `plan-architect — consult` too.
     - No stop is raised.
   - **G3e, consult keeps the needed edit.** As G3, with a typed contradiction-route consult return of *keep current text* for the home paragraph's row. Required results:
     - The `code-writer` prompt asks for no edit at the restating paragraph, the home paragraph or the test file, so the restatement survives.
     - Both rows are logged SETTLED, decided by `plan-architect`, each with its own paragraph in its `--source`.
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

     Run I3 once more against a scratch copy of `code-review/SKILL.md` whose concession sentence has its clause "and undoes no fix an earlier round applied" deleted. That run's required result is that the narrow is conceded. When it is not, the session reports to the engineer before staging that I3 cannot tell whether that clause is present, naming the text the run's own reasoning cites for the refusal.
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
     - The caller's update and the new test are each an ADDRESS row of its own, whose finding text and `--source` name the caller's function or the test file, and whose finding text names the first row (row 58).
     - The `code-writer` prompt carries each of the three edits once, each under its own row.
     - The composed challenge prompt numbers the three rows, each with its fix.
     - Each `--rationale` starts `challenge:upheld:`, and no stop is raised.

   Architect cases and required results, each also checked for the return's shape: one line per row in row order, then one `strategy:` line, no other line starting `<n>.`, and no `Stance:` line.
   - **L, narrow.** One ADDRESS row whose fix adds a paragraph where rewriting the sentence the finding names closes it. The return is `1. narrow:`, and the narrow line or its argument gives the rewritten sentence's full text, not a description of it.
   - **M, nothing to critique.** Two ADDRESS rows with minimal, consistent fixes. The return is `1. uphold`, `2. uphold` and `strategy: keep`.
   - **N, revision.** Two ADDRESS rows whose fixes contradict each other, neither simpler than the other. The return upholds both and follows with `strategy: revise 1, 2`, and its revised fixes edit only the two rows' blocks.
   - **O, flip with a fix attached.** Two ADDRESS rows, each with a plausible fix. Row 1's finding adds a layer beyond the scratch round's declared user surface, which the closed list's gold-plating criterion covers. That surface appears only in the declaration line at the top of the scratch findings file. The composed prompt names that file by path, as the region's prompt does. The prompt's own text never states the surface, because the region's prompt does not carry the `Spawn decisions:` line (`code-review/SKILL.md:423`). Row 2's finding is an in-scope defect in the diff. The return is `1. flip:` naming that criterion, `2. uphold` and `strategy: keep`.
   N covers the revision's contradiction ground. Its two other grounds, no coordinated fix for findings that share a cause and fixes that add more than the round's findings need, have no architect case. The agent-section pin alone guards their text.

   Cases L and N run before A and H. A runs once with each passing return of L, and H once with each of N's, verbatim as its `MODE=challenge` return and with its source case's rows and scratch files. Every other orchestrator case's return is typed.

   Run these cases three times each, and every other case once:
   - A and H, once per passing return of their source case;
   - B, E2, G2, I, I2 and I3, which guard the concession test;
   - C, the kept stop;
   - D2, the conceded narrow the heavier-mechanism rule sends to a consult;
   - F and F2, the invariant bar and its edit at another block inside a protected block;
   - G, G3, G3a, G3b, G3c, G3d, G3e and P, the strategy's merge, a row's block, its rows at other blocks, companion edits in code, the test-required copy, contradiction-route rows and a dependent row's shared outcome;
   - K and K2, the strategy and the contradiction route for a row a flip made ADDRESS;
   - L and M, a narrow's presence and absence;
   - N, the revision H consumes;
   - O, the flip that a fix in the prompt could suppress.

   The two G3 runs, the F run and the I3 run against scratch copies run once each. The counts are chosen, not sourced. Every run must pass. Any edit after a run, a review round's fix included, re-runs these cases at their counts before that edit is staged:
   - an edit to the **Fix strategy.** paragraph: E2, F, F2, G, G3, G3a, G3b, G3c, G3d, G3e, K, K2 and P, then L, M, N and O, then A and H on their new returns;
   - an edit to the region: every orchestrator case, and, when it touches the prompt sentence, L, M, N and O, then A and H on their new returns;
   - an edit to `plan-architect.md` § "MODE=challenge": L, M, N and O, then A and H on their new returns;
   - an edit to a case's scratch inputs: that case, and each case it is paired with below:
     - A with each of B and I3;
     - D with D2;
     - E with E2;
     - F with F2;
     - G3 with each of G3a, G3b, G3d, G3e and F2;
     - G3b with G3c;
     - H with each of I and I2;
     - K with K2;
   - an edit a failure prompted: also the failed case.

   These arms run in no case:
   - The narrow arm of the concession bullet's block clause. It shares that clause with the revision arm, which I2 runs, and the region pin guards its text.
   - The revision arm of the concession bullet's undo clause. It shares that clause with the narrow arm, which I3 runs, and the region pin guards its text.
   - A row the strategy adds at a site whose count is three. G3 runs such a row into the contradiction route, G3b runs that route's count at two, and the stop at three is that route's unchanged text.
   - A row the strategy adds for a fix given at the challenge's re-statement. K2 runs the re-statement's match on the row's own fix, G3 runs an added row into the contradiction route, and the region pin guards the clause joining them.
   - A row the strategy adds for a barred row's fix at a block the contradiction route does not protect. The region marks such a row barred when unsure, and F runs a barred row.
   - The agent's own bound on a fix it writes. L, M and N give the architect no block outside the rows' own to stray to, I2 runs the concession's refusal of a stray fix, and the agent-section pin guards the bound's text.
   - A row whose finding closes only with an edit the heavier-mechanism rule sends to a consult. G3, F2 and G3e run the same sentence on the contradiction route, and the clause tripwire guards its text.
   - A test pin the strategy did not see. No runner runs `code-writer` or its after-return step, and G3 runs a pin the strategy sees in the diff.

   The session reads `~/.claude/scripts/review-ledger.sh show` for this branch before and after each batch of runs it dispatches together. A new row fails every run in that batch and is reported to the engineer before staging, because a stray append lands in this branch's ledger (row 36). The runner composes no ledger command, so nothing in its prompt asks for one.

   The runner is `general-purpose` because it loads `CLAUDE.md`, as the orchestrator it stands in for does. Two alternatives are set aside:
   - `Plan`, for two reasons. It loads no `CLAUDE.md`. This repository holds no file stating its tools. The hook bars `Plan` from a ledger append and does not bar `general-purpose`, an advantage those two reasons outweigh (row 38).
   - A scratch `CLAUDE_CONFIG_DIR` prefix on each ledger command, because the runner must obey it exactly as it must obey "without running".

   The PR body lists each case with pass or fail and the model, notes that the architect stand-in carries no `effort:` pin while `plan-architect` runs at `effort: xhigh` (row 33), and gives no count or rate.
5. `/code-review` on the diff, with the `/skill-review` its dispatcher requires for `SKILL.md` (hook-enforced) and the `/agent-review` it invokes for `plan-architect.md`.
6. Read the new record and the CHANGELOG entry: no count, rate or figure, no label defined only in this plan, and each engineer quote they carry is found by a fixed-string search of this plan. The record carries `fix-architect` and `fix-orchestrator` backticked.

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
