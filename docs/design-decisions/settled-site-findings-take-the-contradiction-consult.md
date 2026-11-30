# A finding at a settled or twice-rewritten site takes the contradiction consult before the engineer

*2026-11-29.*

## Decision

A finding at a site an earlier verdict already settled, or whose site count is two or more, joins the round's `plan-architect` contradiction consult instead of going straight to the engineer. `code-review/SKILL.md` § "Finding disposition" states the rule, its site count and the consult's prompt. This record gives only why the rule has the shape it has.

The change cuts the in-the-weeds questions the engineer answers, without lowering decision quality. A question an architect consult can decide as the engineer would costs the engineer review effort for no gain.

## Why three kinds of finding still go to the engineer

- *An invariant-class finding.* Keep is barred for it, so the consult could only apply a fix or stop. At a site earlier rounds already settled or rewrote, an applied fix that touches a gate's guarantee is the costliest wrong call on this route. The enforcement-invariant rule also asks the engineer again on every re-raise.
- *A same-failure-mode repeat at a live engineer SETTLED that does not carry.* The engineer limited the keep, declined carries, asked to be asked again, or the block changed. A consult answer would put an architect's judgment in place of the engineer's own reservation.
- *A site whose count is three or more, or unknown.* This is the ceiling below. An unknown count cannot be tested against it, so it fails toward the engineer.

A consult keep never carries, so every repeat at a consult-settled site stopped for the engineer before this change. Each such repeat that is not one of the three kinds above now takes the consult. An unsure call counts toward the engineer. On the first two kinds, it does so because each is the engineer's to decide. At the keep verdict, it does so because a consult keep is logged without `--enforcement-invariant` and would otherwise settle a gate finding with no engineer decision. The apply verdict needs no such guard. The enforcement-invariant rule's own disposition for a covered finding is ADDRESS or a blocking stop-and-ask. At a settled or twice-rewritten site, a covered finding never reaches the consult.

## How drift stays bounded

The branch this replaces bounded A→B→C drift, where successive findings at one site each win under a different rule. The consult's standard lets each such finding win on its own terms, so the standard alone does not bound it. Two rules do:

- *No reversal.* At a settled or twice-rewritten site, a fix that would make a change an earlier keep there declined, or break the rule an earlier fix there applied, is never applied. The finding is *keep current text* when the standard keeps the text, and *cannot choose* otherwise. A fix that reverses no keep and breaks no earlier rule is convergence, not drift.
- *A site ceiling.* The site count adds one for each earlier round that applied a fix or took a consult keep at the site. A finding at a count of three or more goes to the engineer. A keep changes no text, but its round counts, because each consult restarts the round-cap gate's count. Uncounted keeps would let one site restart that count in every round. A re-keep's `--ref` retires the earlier keep, and `show --out` still lists it, so its round still counts.

Three is the smallest ceiling that lets the consult decide a finding at a twice-rewritten site, whose count is already two. It is a design choice and was not measured.

### Rounds that restart the round-cap gate's count

Every `plan-architect` consult restarts the round-cap gate's count, and a contradiction consult does so without asking the foundation question. `round-cap-consult-rearm.md` owns the counter and accepts that residual for a narrow consult.

This change keeps the residual's shape and raises its per-site constant. A round restarts the count through this route only by running a contradiction consult. When that consult sends no finding to the engineer, its round adds one to the site count of every site where it decided a finding. A site at three sends every later finding to the engineer. Rounds that restart the count through this route with no engineer stop therefore number at most three per site in the PR. The earlier route allowed one where the earlier fix was counted and two where it was not. A run spread across many sites can restart the count in as many rounds as the per-site bound allows at each site.

## Text the engineer chose to keep

A site holding a live engineer SETTLED stays with the engineer when the consult would change it. A consult *keep current text* verdict there resolves the finding and leaves the engineer's decision live, because it logs a consult keep with no `--ref` to the engineer's row. A consult *apply* verdict there is a blocking stop-and-ask that relays the consult's argument beside the engineer's quote. The ledger lets a consult SETTLED supersede a consult decision and never an engineer's, so the engineer's decision cannot be retired by an architect's keep.

## Alternatives set aside

- *Site history in the consult's prompt alone.* The judgment standard lets a finding win whenever the current text has the defect it names under a stated rule. History informs that judgment without constraining it, so a consult that sees A→B under one rule still approves C under a second rule even when C breaks the first. History alone also hands the engineer's reserved questions to the consult and puts no limit on churn that breaks no rule.
- *The round-cap gate as the only bound.* Every contradiction consult restarts its count, so more contradiction consults delay its foundation check rather than bring it forward.
- *Moving only settled sites to the consult.* It keeps the old bound, but every third finding at a twice-rewritten site would still reach the engineer, and the change covers both branches.
- *Excluding engineer-decided sites from the consult.* Every different-failure-mode finding there would still reach the engineer, including the ones the consult dismisses.
- *Letting the consult apply a fix at an engineer-decided site.* It would change text the engineer chose to keep on an architect's word alone.
- *A foundation question in the settled-site consult.* A re-plan verdict ends the round before any reviewer spawns, and a contradiction consult runs after the round's reviewers, so the region would carry a second variant of that routing. A foundation concern already reaches the engineer as an open decision in a return with no explicit verdict.
- *A branch-level count of settled-site consults that forces a stop.* Counting them needs a new value in the ledger library's closed `CONSULT` verdict set, a step in the region that logs it, and a second counter beside the gate's own.
- *Not restarting the gate's count on a narrow consult.* It needs a third first-line value in `plan-architect`, the recorder and the review-trace classifier, and it changes the counter `round-cap-consult-rearm.md` owns.
- *A config key that turns the route off.* It adds a config row and a call on every round for every stow consumer, for a prose rule one revert removes.

## Accepted residuals

- The new rules are pinned by text and unmeasured. No eval covers the contradiction route, and the tests pin the region's wording and the ledger's behavior, not the consult's judgment.
- Below the ceiling, one architect judgment decides each finding at a settled or twice-rewritten site that is not one of the three kinds that go to the engineer, the trust the route already places in a first-time contradiction consult.
- A round whose only contradiction-route findings sit at such sites can now run a consult, which restarts the gate's count with no foundation question. At most one consult is added per round, because one consult carries every finding on the route.
- The ceiling of three is unmeasured.
- A consult-applied fix is an ordinary ADDRESS row, which the PR-body block does not persist, so an engineer overturn of an applied fix leaves no record that ties it to this route. Only the text of the no-reversal rule and the ceiling constrains an apply.
- Stop logging lands after this change, so no per-stop baseline from before it exists.

## Revert

An engineer overturn of a consult keep at a settled or twice-rewritten site, logged as a reopen (`ADDRESS --ref <id> --relog` naming a `plan-architect` row), is the signal to revert. Reverting means reverting the region wording, its pin, the carry-rejection messages and their tests, and the records together in one commit. Ledger rows written under the change need no migration, because the library change is message text only.
