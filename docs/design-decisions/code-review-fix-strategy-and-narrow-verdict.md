# `/code-review` decides a round's fixes as one strategy, and the disposition challenge critiques it

*2026-12-11.*

`claude-skills/skills/code-review/SKILL.md`'s **Fix strategy.** paragraph and its `DISPOSITION_RULE:code-review-disposition-challenge` region are canonical for the rules, and `claude/.claude/agents/plan-architect.md` § "MODE=challenge" is canonical for the architect's side. This record restates none of them. It states why the rules have this shape.

## Who writes the strategy

The orchestrator drafts the strategy and the architect critiques it, per row and as a whole, in the one `MODE=challenge` dispatch the round already makes. The engineer allowed either order: "I actually think it would be better for the architect to write a strategy for the findings here and orchestrator critique or vice versa." The whole-strategy critique was the engineer's choice: "Add a whole-strategy critique".

An architect-authored round plan is the split [the not-adopted fix-plan pilot](architect-fix-plan-pilot-not-adopted.md) tried, and it found no detectable benefit, added consult cost and a failed invariant guardrail. [The standing-rule record](architect-disposition-challenge-standing-rule.md) kept the orchestrator authoring every disposition for that reason. Here the architect never authors a disposition: its critique cannot change one, never reaches a barred row, and leaves the orchestrator's fix in place when it is missing or not conceded.

## Why `narrow` and the `strategy:` line are challenge verdicts

The challenge could only uphold or flip a row, so it could not say "fix it, but simpler". Adding a third verdict to the dispatch the round already makes costs no new dispatch, and a separate strategy dispatch or a new mode would need both consult classifiers, `CONSULT_CLASSIFICATION_TABLE` and the round-three latch carve-out.

A narrow's bar is the engineer's: "is there a simpler solution to this finding as opposed to just fixing it as is". The engineer added: "it's not just like delete the text, right? Because I think that's overly simplistic." A simpler solution is therefore a rewrite, a deletion, a shape the file already uses, a lighter mechanism, or another row's fix.

The `strategy:` line carries what no single narrow can: a joint change across several rows, or a contradiction between two fixes. It names its rows, so it is conceded whole or not at all and a merged fix never splits.

## The outcome tags

This record decides two outcome tokens, `fix-architect` and `fix-orchestrator`. Each replaces `upheld` on a row with a narrow verdict, or a row a revision names, and says whose fix the row carries.

- They follow the region's shape for a contested row: the event, then whose position won.
- They share no stem with the `narrowed` and `unnarrowed` scope values, so a tag reads without counting positions.
- One pair serves a narrow and a revision, because both decide only whose fix a row carries.
- `upheld` no longer marks a row a revision names, even though that row also carries an `uphold` line.

## Why an unconceded critique raises no stop

The issue that proposed a `narrow` verdict also proposed escalating an unconceded narrow to the engineer. This design departs from that. Both fixes close the finding, so the question would be about fix shape, the kind of question the engineer's ask for fewer questions rules out. The standing rule already settles a dispute on an ADDRESS row without a stop, and this change follows it.

## Right the first or second time, with no cap

The engineer rejected limiting findings on new wording: "The naive approach of stopping or limiting findings on new wording is incorrect. I think the correct approach is getting it right the first or second time at most."

- No finding is capped or skipped. The strategy and the critique act on fixes, never on which findings reviewers raise or how they are dispositioned.
- [The cumulative-review record](cumulative-review-exempts-no-finding-class.md)'s 2026-11-27 amendment says to curb scope growth by shrinking each fix rather than the set of findings. The simplest-fix clause and the narrow verdict do that.
- The next round's landed-fix check confirms each earlier fix landed as its finding required. Step 1.5's stale-claim check and the next round's reviewers raise a site a fix left stale as a finding at that site.
- The escalation the second dispatch and the site counts already make stays: `subagent-delegation/SKILL.md` § "Implementation work → `code-writer`" and `code-review/SKILL.md` § "Finding disposition".

## Stops and the ledger

The strategy and the critique add no stop rule, rule id, Stop records bullet or `--architect-matched` stop, and leave `review-ledger.sh` and `_review-ledger-lib.sh` untouched. The engineer chose that scope: "Drop it, extend only for new stops (Recommended)". Their new paths reach only existing stops:

- An edit a fix needs at another block becomes a finding of its own, which reaches the contradiction route's consult and stops like any other finding.
- A row whose finding needs another row's edit waits for any consult or stop that takes that row, and takes no consult or stop of its own while it waits. A row the enforcement-invariant rule or a loaded project layer bars from DEFER that cannot land every edit its finding needs this round reaches the stop that rule prescribes. An answer to fix at that stop lands those edits and reopens any row whose keep held one back. When the row it waited on is invariant-class too, any stop that row takes comes first, and the waiting row's own stop follows only when that stop's answer keeps the text.
- A flip refused because another finding of its coordinated fix needs the row's edits keeps the row ADDRESS with no stop.
- A fix the re-statement gives a row, and each row it adds, reach that route through the re-statement's match.
- An unconceded narrow or revision keeps its rows' fixes and raises nothing.
- A narrow on a DEFER row joins the existing no-verdict stop.
- A conceded fix that needs a heavier mechanism takes the heavier-mechanism consult and its existing disagreement stop. A fix the architect makes lighter can skip that consult, because the region's consults wait for the challenge.

A fix taken from the architect writes an ADDRESS row, never SETTLED, so no `plan-architect` decision carries across rounds.

## The invariant the strategy and the challenge keep

- An edit the round dictates reaches a block only through a finding row at that block, except a site fixed after a `code-writer` return, which Known gaps names.
- The contradiction route matches only finding locations, so the invariant lets its undo, settled-site and count checks see every block a dictated edit reaches.
- A fix therefore edits only its row's block, the one its `--source` names, and an edit it needs at another block becomes a finding of its own.
- A test-required copy of a row's changed text is the stated exception, because its text can only follow its origin, where that route checks the edit.
- An architect fix edits only where the **Fix strategy.** paragraph lets its row's fix edit, because the architect cannot see that route's ledger.
- The concession refuses an architect fix that would undo an earlier round's fix.
- The challenge's re-statement matches that route to a fix it gives a row.

## Why a coordinated fix is the unit

Barring and the flip, narrow and revision concessions each judge a coordinated fix as one unit, not one row. Each rule that moved one row of a coordinated fix without the rest left a path to a half-applied fix, and each sentence added to close one path left the next, so the unit changed instead of a further sentence. A consult or a stop decides the row it takes, not its coordinated fix. The landing rule keeps that from half-applying a fix: a row whose finding needs that row's edit waits for it, so no row's edits land without every edit its finding needs.

The challenge region bars every row of a coordinated fix that holds a finding barred from DEFER, and concedes a flip of an ADDRESS row only when every other finding of its coordinated fix still closes without that row's edits.

Two costs follow. A row that shares a coordinated fix with a row whose finding is barred from DEFER loses the architect's critique. A carrying row that other rows need cannot be flipped alone. Both leave the orchestrator's fix in place.

## Line count

`claude-skills/skills/code-review/SKILL.md` stays at its line cap. The added lines are paid for by deleting text restated elsewhere in the file, per `docs/skills.md` § "Skill architecture notes".

## How to tell whether questions fell

The owner makes a private read with `review-ledger.sh show`. It reads `--stop` rows by rule id and the `challenge:fix-*` tags, and compares rows logged before this change merged with rows logged after it. The owner makes the read once branches other than the one that carried this change have been reviewed under it, and revisits the change if the contradiction-route and round-cap stops did not fall.

- It reads contradiction-route stops on finding rows with the lane `orchestrator` apart, because each row the strategy adds at another block carries that lane and can add such a stop.
- A `STOP` row carries no lane, so it is attributed through the finding its rationale names.
- No figure from the read is published.

## Cost to every stow consumer

- No new dispatch.
- The challenge prompt grows by each numbered ADDRESS row's fix.
- The architect reviews every numbered ADDRESS row's fix and the strategy as a whole on its Opus `effort: xhigh` dispatch, the largest new cost.
- The revision and narrows wait for flips.
- Each row the strategy adds at a block a fix needs, companion edits in ordinary code fixes included, adds a row to the disposition and the ledger, and to the challenge prompt unless the contradiction route takes it.

## Known gaps

- An invariant finding the orchestrator does not recognize as one can get a lighter fix that leaves the hole open. Only the next round's landed-fix check catches it.
- The fix of every row in a coordinated fix that holds a finding barred from DEFER, and the fix of a row that became ADDRESS or was raised at the challenge's re-statement, are the orchestrator's alone, because the architect never sees them.
- The strategy searches for no other site that states what a fix changes. Such a site stays stale until Step 1.5's stale-claim check or a later round's reviewer raises it as a finding at that site.
- A row added for an edit a coordinated fix needs at another block still lands its edit when a conceded flip or narrow leaves that fix no longer needing it. The edit closes that row's own finding, so no test refuses it, and a later round's reviewer raises it at that block.
- A row no rule bars from DEFER, whose finding needs an edit that a consult or a stop does not apply this round, lands nothing and stays ADDRESS, and the next round's landed-fix check raises it. A row whose finding closes on its own lands even when another row of its coordinated fix does not, so its edit can sit beside text it was written to agree with until a later round's reviewer raises it.
- A barred row's coordinated fix holds only the rows its edits and blocks reach. Two cases can leave a barred finding open, caught only by the next round's landed-fix check:
  - A barred fix relies on text at a block it does not edit, which an unbarred row's conceded narrow or revision rewrites.
  - A barred row's block and an unbarred row's block, of which one sits inside the other, such as a paragraph inside a function, because neither the **Fix strategy.** paragraph nor the contradiction route says whether such blocks are shared.
- The invariant covers the edits the round dictates. `code-writer` fixes what its own diff review finds, dictated text included, so it can edit a block no row names. No step checks the landed edits against the rows. Every dispatch already has this property.
- Another site that `code-writer` reports inside a block the contradiction route protects can be fixed after its return with no route check.
  - The step is `subagent-delegation/SKILL.md` § "After a `code-writer` return".
  - That step acts after the route has run, so closing it needs its own design, which is a follow-up. Its target is this record's invariant: the parent would record such a site as a finding row, which the next round's contradiction route matches, and would never have it fixed directly or inside another row's fix.
  - A test-required copy is outside that target. A pin the strategy did not see reaches that step as a change `code-writer` left unwritten. The pin then changes with its origin and takes no row of its own.
- The stop a barred row takes when it cannot land every edit its finding needs has three gaps:
  - The landing sentence is silent on whether an accepted plan revision lands, while the plan-revision follow-up in the heavier-mechanism rule treats a revision as the fix for the row that tripped it. A barred row waiting on a heavier-mechanism consult that returns Endorsed with a plan file may therefore land through the plan revision or take its rule's stop. No behavioral case reaches that return, because every runner prompt states that the scratch round has no plan file.
  - An answer to fix at that stop reopens a row whose keep held an edit back. The reopen retires that keep without asking again. That keep may be the engineer's own earlier decision, and the stop's text does not name the row.
  - No behavioral case runs the invariant-rule arm of the sentence on a waiting row. The layer arm runs on a layer-barred row, both when the row takes its stop and when an answer to fix lands its edits, and the invariant arm stands only on the case that gives the first of two invariant-class rows its stop.
- A `fix-*` outcome is settled with no human and shows only in the branch's ledger, not the PR body, as a `disputed-orchestrator` row does.
- Nothing published measures whether rounds or questions fall.

## Rollback

Revert the skill, agent and test edits as one unit, because the test pins equal both texts.

## Alternatives set aside

- *The architect drafts and the orchestrator critiques.* See "Who writes the strategy".
- *A separate strategy dispatch, as a new mode or a consult, before the challenge.* It adds a second Opus dispatch per round and needs both consult classifiers, `CONSULT_CLASSIFICATION_TABLE` and the round-three latch carve-out.
- *The whole-strategy critique as narrows only.* A joint change, or a contradiction between two fixes, is not a simpler fix for one row, and a merge split across several narrows could be half-conceded.
- *Escalating an unconceded narrow or revision to the engineer.* See "Why an unconceded critique raises no stop".
- *Base precedent as a ground for a flip.* It grounds a narrow, since a shape the file already uses is simpler, but never a flip toward DEFER, because "Pre-existing gap" is an invalid DEFER rationale.
- *An architect ground for a site a fix misses.* A per-row verdict that widens a fix runs against the narrow bar. The architect cannot tell which blocks the contradiction route protects. The strategy searches for no such site, so a ground for one would critique it for a step it does not take.
- *Letting a fix edit a block the contradiction route protects.* Such an edit skips that route's undo, settled-site and count checks, and leaves no row at that block for the count.
- *Every row of a coordinated fix taking the outcome of the row a consult or a stop takes.* Each outcome that did not fit another row needed a sentence of its own, and each such sentence closed one gap and opened the next. Setting it aside gives up three protections: a shared-cause row whose finding closes on its own lands even when its partner's edit does not, a contradiction-route consult that gives two rows of one coordinated fix different verdicts no longer stops at once, and a coordinated fix whose routed row and waiting row are both invariant-class can take two sequential stops.
- *Re-deciding a waiting row's fix in the same round once the edit its finding needs does not land.* A re-decision needs its own outcome and ledger form for a finding no edit at its own block closes. The waiting row stays ADDRESS with nothing landed instead, and the next round's landed-fix check raises it.
- *Searching the diff's files for every other site that states what a fix changes, and raising each as a row or naming it in its origin's fix.* Searching and editing in one step puts edits at blocks no finding names, so the contradiction route would need a clause for each way such an edit can slip past it. A site named only inside its origin's fix also leaves no row at its block, so a later round's site count misses that block. The search can be reconsidered if the owner's private read of the stop records shows re-raises at sites a fix left stale driving stops.
- *Leaving out of an architect fix each edit at a block the contradiction route protects, and judging the rest.* It would need that route's history file at the concession for blocks the route never examined. Bounding each architect fix to where its row's fix may edit needs no ledger read the route did not already make.
- *Running the strategy, or the challenge, in a `/review-pr` pass.* That pass reports findings and changes nothing, merges findings that share a root cause into one, and already asks the architect whether the findings are proportionate.
- *A new `DISPOSITION_RULE` block for the strategy.* The ledger wiring test makes every block a `--stop` id, so a block that raises no stop would force a library id for nothing.
- *Raising the line cap, or a co-located auxiliary file.* The cap rule frees lines by deleting restated text and bars an auxiliary file as a route around a cap.
- *Moving one row at a time, with a sentence for each path where one row of a coordinated fix moves without the rest.* Each such sentence closed one path and left the next. The unit that barring and the concessions judge moves to the coordinated fix instead, and the landing rule keeps a dependent edit from landing alone.
- *Barring by block, with every other rule left moving one row.* It closes the barring paths alone. A conceded flip would still leave another finding of the coordinated fix without an edit it needs.
- *A conceded flip that takes every row of its coordinated fix to DEFER.* The other rows' findings would end DEFER with no closed-list criterion of their own. Refusing the flip keeps every row ADDRESS with no stop instead.
- *Capping or ignoring findings on new wording.* The engineer rejected it.
