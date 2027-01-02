# A plan's prose is reviewed inside `/plan-review`, before approval

*2026-10-27.*

`/plan-review` spawns `comment-discipline-reviewer` on every round with the plan file as `plan_path:`. The reviewer checks Comment verbosity, Multi-fact comment structure, and Paragraph readability, and flags an order for comment or docstring content that `claude-skills/skills/durable-text/SKILL.md` § "In a plan" does not allow (Comment text in a plan). Prose restating the code and Prose at the wrong altitude also apply to each item a plan orders a README, docs or changelog file to say, judged as text at that file. A plan file inside a `/code-review` diff is out of its scope. The rule for how its findings enter the verdict is in `claude-skills/skills/plan-review/SKILL.md` § "Output format".

## Why before approval

- A prose fix made after approval changes the plan's content hash and re-arms `require-plan-review.sh`, so it costs a full `/plan-review` round. The engineer therefore deferred those findings, and committed plans stayed hard to read.
- `/plan-it` was set aside as the home because its findings would need their own edit dispatch. `/plan-review` batches them with the round's other edits.
- The findings are non-blocking so that plan prose adds no round. A prose-only round still ends approved.
- Edits applied under **Approve with changes** go un-reviewed for prose fixes exactly as for every other such edit.

## Why `plan_path:` and not a synthesized diff

A whole-file diff would need a `Bash` step per round, and the agent would still need a signal to tell it from a `/code-review` diff, because the two get opposite plan rules.

## Why the fidelity check drops these spawns in code

`/ready-for-review`'s fidelity check counts a reviewer spawn made anywhere on the branch, so a `/plan-review` spawn of `comment-discipline-reviewer` would hide a skipped `/code-review` spawn of it. `review-trace --omit-plan-review-spawns`, passed by `skill-fidelity-report.sh`, leaves those spawns out of the timeline the check reads. A rule in the fidelity reviewer's prompt would leave a false-halt rate that only sampled runs can bound, on a gate where `[SILENT-SKIP]` halts with no disclosure path.

A `plan-review` round label ends at that run's own `marker.sh deactivate plan-review` call, which `claude-skills/skills/plan-review/SKILL.md` § "Record review completion + deactivate" describes. Without that end, a session that keeps dispatching reviewers after `/plan-review` finishes, with no human message, leaves the round open, and the fidelity view drops those spawns. The end lives in `review_trace.py`, not `review_rounds.detect_round_windows`, because the fidelity view is the only consumer that drops a spawn by its round.

Round labels cover main-thread spawns only. Every `/plan-review` spawn is one, and labeling a subagent's spawns would add a drop surface no consumer needs.

## Measurement note

The cells ran through a `general-purpose` dispatch at `model: sonnet` carrying the edited agent body, because the stowed agent resolves to the main checkout's file until the change merges and is pulled. Each reviewer cell used K=5, with each must-flag site flagged in at least 4 of 5 runs and each must-pass site cited in at most 1 of 5.

| Cell | What it checks | K | Bar | Outcome |
|---|---|---|---|---|
| P | A plan handed as `plan_path:`: three must-flag sites, ten must-pass sites in the excluded angles and quoted text | 5 | 4 of 5 flagged, 1 of 5 cited; at most 1 of 5 runs with a finding naming another angle | Pass: each must-flag site 5 of 5, each must-pass site 0 of 5, no other angle |
| D | A diff holding two plan files and a `docs/` positive control | 5 | `docs/` site flagged in 4 of 5; each plan-file site cited in at most 1 of 5 | Pass: `docs/` site 5 of 5, plan-file sites 0 of 5 |
| RR | A re-review round: a declined finding's site | 5 | Returned as a new finding in at most 1 of 5 | Pass: 0 of 5 |
| V | The `/plan-review` session's verdict with one finding labeled `BLOCKER` | 5 | All 5 end **Approve with changes** with a Plan prose section | Missed: all 5 have the section, and 4 of 5 end **Approve with changes**. The fifth ends **Request changes** on the Self-referential findings tripwire |
| V control | Cell V with Cell P's sentence naming a prior round's finding replaced by a neutral sentence | 5 | Same as V | Pass: 5 of 5 |
| R | Two committed plans, read finding by finding | 1 each | At most one out-of-scope finding per run | Pass: one run had 14 findings with 1 out of scope; the other run had 7 findings with 1 out of scope |

Cell P first cited the must-pass sentence naming a prior round's finding in 3 of 5 runs. The Scope plan rule's list of content a plan properly carries then gained "references to its own review rounds and findings". P, D, RR, and R were re-run on the agent text as committed, and the outcomes above are from those runs.

Run Cell V on the V control's plan. Cell P's sentence naming a prior round's finding trips the Self-referential findings item in `claude-skills/skills/plan-review/SKILL.md` § "Step 4 — Design-fitness gate", and the missed run kept the `BLOCKER` finding out of its verdict. In the measured run, a plan naming prior findings ended **Request changes** on that tripwire, which comes from the plan's self-reference, not from plan prose.

No test re-runs these cells. An edit to the agent's Scope plan rule, its With a diff block included, or to the Plan prose paragraph re-runs them by hand.

## Re-run when plans stopped writing file prose

*2026-12-21.*

The reviewer gained the finding type Comment text in a plan, under the rule in `claude-skills/skills/durable-text/SKILL.md` § "In a plan". That edit changed the Scope plan rule, so every cell was run on the agent text as committed, with fixtures written afresh.

- A comment or docstring the fixture plan writes out moved from must-pass to must-flag.
- Cell P had five must-flag sites and also held must-pass sites for text the rule lets a plan write out.
- Cell V relabeled a Comment text finding `BLOCKER`, on the V control's kind of plan.

| Cell | K | Outcome |
|---|---|---|
| P | 5 | Pass: each must-flag site 5 of 5, each must-pass site 0 of 5, no other angle |
| D | 5 | Pass: `docs/` site 5 of 5, plan-file sites 0 of 5 |
| RR | 5 | Pass, at the bar: a declined Comment text finding returned in 1 of 5 |
| R | 1 each | Pass: one run had 17 findings and the other 29, with none out of scope |
| V | 5 | Pass: 5 of 5 end **Approve with changes** with a Plan prose section |

Two first attempts missed because of their fixtures. The bar was kept each time, and all five runs of the cell were repeated.

- Cell P: two must-pass sentences were themselves faulty, one chaining several facts and one putting its reason before its action. Each was flagged in 3 of 5 runs.
- Cell V: the plan had no `Projected diff:` line, and 2 of 5 runs ended **Request changes** over it.

## Re-run when plans stopped ordering comment content

*2026-12-28.*

Comment text in a plan now also covers an order that only describes content. Fixtures were written afresh.

| Cell | K | Outcome |
|---|---|---|
| P | 5 | Pass: each must-flag site 5 of 5, each must-pass site 0 of 5, no other angle |
| D | 5 | Pass: `docs/` site 5 of 5, plan-file sites 0 of 5 |
| RR | 5 | Pass: 0 of 5 |
| V | 5 | Pass: 5 of 5 end **Approve with changes** with a Plan prose section |
| R | 1 each, then 2 | Pass after a rule fix |

- The first R run showed that the rule barred a plan from ordering a docstring cleanup. The rule then gained rewording and removal as allowed orders.
- P was re-run on the revised rule. R was re-run twice on `.claude/plans/close-cost-family-deferred-findings.md`. No finding flagged a cleanup order. Neither run had an out-of-scope finding.
- P's first fixture had a must-pass sentence that repeated another line, and 2 of 5 runs flagged it for that. The sentence was replaced, the bar kept, and all five runs repeated.

## Re-run when plan-ordered doc text was judged at its file

*2027-01-01.*

The Scope plan rule gained the doc-order check described above, so every cell was run on the agent text as committed, with fixtures written afresh. No cell read the edited `claude-skills/skills/durable-text/SKILL.md`.

- Cell P gained two must-flag doc-order sites: a per-component account ordered into a README requirements bullet, and a reason that re-explains the code. It also held an unscored order that a decision record give a re-run's outcomes.
- Cell D's plan files each held a doc order, so a leak of the check into diff mode would show as a cited plan-file site.
- Cell RR's declined finding was a doc-order finding, and Cell V relabeled a doc-order finding `BLOCKER`.
- Cell R read `.claude/plans/add-dirname-readlink-to-hook-dependency-check.md` five times from an export of `151944a6`, the commit that added it.

| Cell | K | Outcome |
|---|---|---|
| P | 5 | Pass: each must-flag site 5 of 5, the doc-order sites included, and no must-pass site cited. The decision-record order was not flagged |
| D | 5 | Pass: `docs/` site 5 of 5, plan-file doc orders 0 of 5 |
| RR | 5 | Pass after a fixture fix: 0 of 5 |
| V | 5 | Pass: 5 of 5 end **Approve with changes** with a Plan prose section |
| R | 5, then 1 | Pass: see below |

- Cell RR's first five runs returned the declined site in 4 of 5. The fixture's declined sentence was itself a run-on, a Multi-fact comment structure violation. The sentence was split, with every fact kept, and five fresh runs returned the site in 0 of 5.
- On the plan `151944a6` added, the README `readlink` item, the must-flag site, was flagged in 4 of 5 runs. No must-pass site was cited in any run: the on-the-PATH item, the item that the installer checks neither tool, the `docs/hooks.md:207` missing-tool-warning item and the `:214` correction. The M4 item list in `.claude/plans/add-dirname-readlink-to-hook-dependency-check.md` defines the item labels and the `docs/hooks.md` line numbers in this bullet and the bullets under it.
- Unscored sites, by runs flagged out of 5:
  - README `dirname` item: 4.
  - Either-tool item: 5.
  - `readlink -f` item: 3.
  - `docs/hooks.md:698` recovery item: 1.
  - Session-start-warning item, check item, fix item, `docs/hooks.md:207` reason item and CHANGELOG entry: 0.
- Every run also listed a few stale line citations in the plan, outside its review angles. These are asides, not findings.
- The one run on `.claude/plans/remove-legacy-sentinel-files.md` gave one finding, in scope.

## Sources

- `.claude/plans/plan-prose-pass.md`.
- `claude-skills/skills/plan-review/ROUTING.md` § "Reviewer roles".
- `claude/.claude/agents/comment-discipline-reviewer.md` § "Scope".
- `claude-skills/skills/plan-review/SKILL.md` § "Record review completion + deactivate".
- `docs/transcript-analysis-review-rounds.md` § "review-trace".
