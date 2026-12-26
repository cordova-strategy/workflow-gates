# Additive review findings need a real use

*2026-12-21.*

`claude-skills/skills/code-review/SKILL.md` § "Finding disposition" states when a finding whose fix only adds test, check or doc coverage is ADDRESS and when it is DEFER. Its checklist item 13 covers the controls that `test-conventions/SKILL.md` § "Security controls require both allow and deny paths" names, with one allow test and one deny test per control.

## Why

In a long review of a branch in this repository, later rounds re-added deny tests for states only a planted entry produces, which the branch's plan had cut as answers to hypothetical concerns. ADDRESS cost nothing, the disposition challenge upheld the additions, and each added test gave the next round new surface. Item 13's wider scope, read per arm, fed the same loop.

The fix sits in the guidance, not the ledger: `review-ledger.sh` already requires a rationale on every ADDRESS row, so the wording that made ADDRESS free was the skill's.

## Relation to the defect-class exit rule

[defect-class-exit-rule.md](defect-class-exit-rule.md) declined parts 1 and 2 of an exit rule that would ADDRESS only a false statement, a wrong behavior or a documented behavior with no test, and DEFER test-pinning grain under the closed-list criteria. The engineer's reason was "for this sample, the deferrals are unacceptable". This rule defers only a fix that adds test, check or doc coverage when no checklist item or real use names it, under criterion 3. A finding that shows shipped code, a shipped test or shipped text wrong stays ADDRESS. This rule does not reintroduce that class-wide deferral. That record's open part, about fixes that add a mechanism, a test family or prose, stays open.

## Trade-off of item 13's per-control unit

- With one deny test per control, deleting the arm that closes one of a control's further bypass paths can leave every test passing.
- A control enforced at several sites, for example per route or per handler, also keeps one deny test, so deleting the guard at a second site can leave every test passing.
  - One deny test for several sites departs from the per-endpoint-or-boundary volume in the integration row of `test-conventions/SKILL.md` § "1. Test pyramid".
  - It also departs from the "test unauthorized callers" line in that file's "Happy path alone is insufficient when:" list.
  - `ciso-reviewer` and `staff-sdet` still raise the missing site's test as a finding, which is DEFER unless the orchestrator counts the call that site's guard rejects as typical use.
  - The enforcement-invariant bar fires on a later diff that deletes a site's guard only when a review round notices the deletion.
  - Checklist item 28 asks for auth on every new endpoint, so it catches only a new site shipped without a guard. It loads only for a Backend-domain diff.
- Even under a declaration such as `input=untrusted`, which puts a planted entry inside the declared surface, the real-use rule still DEFERs a coverage addition only a planted entry reaches, beyond item 13's unit.

## Known gaps

- An injection or sanitizer defense that is neither access control nor a privilege boundary falls outside item 13's test override. Even its first deny test is DEFER unless the orchestrator counts the input it rejects as typical use, even under `input=untrusted`. For a Backend-domain diff, checklist item 29 still asks that the validation exist.
- A reviewer can still phrase a coverage gap as a surviving mutant, and a lenient orchestrator can file it as showing something wrong.
- A borderline typical-use ADDRESS stays ADDRESS unless the orchestrator concedes the disposition challenge's flip.
- A change whose purpose is a rare-state or I/O-error path keeps that path's test only when the orchestrator counts the path's own trigger as typical use, since no checklist item asks for a test of new behavior in general.
- Reviewers keep raising per-arm findings, and each costs a DEFER row.
- Unless the orchestrator reads a gate, hook or marker check as a control item 13 covers, a deny arm only a forged, stale or hand-written entry reaches is DEFER. Deleting that arm can then leave every test passing. The enforcement-invariant bar fires on a diff that opens a path once a review round notices it.
- Checklist item 10 in `code-review/SKILL.md` carries a typical-use condition, so naming the item does not make an additive finding ADDRESS unless the orchestrator counts as typical use the case or setup, such as a memory-limited container the code ignores by design, that breaks the limitation the finding would document.
  - Such a limitation reaches a PR body's deferred-findings table, or the findings `/review-pr` posts, only when a reviewer raised it, since item 10 does not ask the orchestrator to raise it.
  - The orchestrator's own pass can miss a deployment or environment assumption, such as single tenancy, that typical use does break, since nothing in item 10 points the orchestrator at one.

## Alternatives set aside

- A new closed-list criterion for coverage additions: criterion slugs are a fixed list in two scripts, and criterion 3 already rests on Step 1's implementation-fitness answer.
- Routing coverage additions to criterion 5: its first condition never qualifies with an `undeclared` field.
- Defining a real use as any actor the declaration admits: an `undeclared` field excludes nothing, so every planted entry would count.
- Keeping the ADDRESS default whole and only widening criterion 3: the burden would stay on DEFER.
- Tightening reviewer charters or the Exclusions list: that changes what reviewers raise, not how a raised finding is dispositioned.
- A DEFER criterion for a finding the branch's plan had cut, and a size cap on rows the disposition challenge upheld in a staged-diff round: the first keys on plan provenance, the second caps a count without asking what a finding shows.
- Citing the producer of the covered state in place of typical use: decidable only for on-disk data an in-repo writer makes, and for external input provenance cannot tell one I/O error from another.
- An I/O-errors clause, in any wording: it admits a per-site injection test for every `OSError` arm, and an I/O error cannot be told from a rare state.
- A closed list of real-use sources, or a clause per rare setup: it needs a new patch for every setup it misses, so it compounds as a defensive layer.
- A sentence appended to criterion 3 naming the only way to reach the covered state: it relabels what the Finding disposition section already decides, and any example of such a way primes tests for it.
- Keeping input validation in item 13: every parse filter on untrusted data would become a control owed tests.
- A `docs/design-decisions.md` §16 citation after "ADDRESS is the default": the rule reads without it, so the sentence carries none.

## Sources

- `claude-skills/skills/code-review/SKILL.md` — Finding disposition and checklist item 13
- [finding-disposition-by-review-surface.md](finding-disposition-by-review-surface.md) — the ADDRESS default this rule narrows for coverage additions, and the rule that size is not a disposition axis, which stands
- [defect-class-exit-rule.md](defect-class-exit-rule.md) — the class-wide deferral this rule does not reintroduce
