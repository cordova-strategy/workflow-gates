# Additive review findings need a real use

*2026-12-21.*

`claude-skills/skills/code-review/parts/DISPOSITION.md` § "Finding disposition" states when a finding whose fix only adds test, check or doc coverage is ADDRESS and when it is DEFER. Checklist item 13, in `claude-skills/skills/code-review/parts/CHECKLIST.md`, covers the controls that `test-conventions/SKILL.md` § "Security controls require both allow and deny paths" names, with one allow test and one deny test per control.

## Why

In a long review of a branch in this repository, later rounds re-added deny tests for states only a planted entry produces, which the branch's plan had cut as answers to hypothetical concerns. ADDRESS cost nothing, the disposition challenge upheld the additions, and each added test gave the next round new surface. Item 13's wider scope, read per arm, fed the same loop.

The fix sits in the guidance, not the ledger: `review-ledger.sh` already requires a rationale on every ADDRESS row, so the wording that made ADDRESS free was the skill's.

The covered-use condition, stated below, answers a second failure. A real use reaching the code admits nearly any extra assertion in new code, however unlikely the regression. So test-only findings the engineer read as gold plating were still fixed.

A replay of past findings was run before adopting the condition. It was too small to separate the wording's effect from run-to-run variation, so the wording rests on its logic.

## Relation to the defect-class exit rule

[defect-class-exit-rule.md](defect-class-exit-rule.md) declined parts 1 and 2 of an exit rule that would ADDRESS only a false statement, a wrong behavior or a documented behavior with no test, and DEFER test-pinning grain under the closed-list criteria. The engineer's reason was "for this sample, the deferrals are unacceptable".

This rule defers a fix that only adds test, check or doc coverage, under criterion 3, in two cases:

- No checklist item or real use names it.
- The covered-use condition applies: only a real use supports ADDRESS, the fix adds or tightens a test or check, and a test or check already covers that use.

The covered-use condition overlaps part 2, test-pinning grain, and is narrower. It never defers a finding that the exceptions in `claude-skills/skills/code-review/parts/DISPOSITION.md` § "Finding disposition" cover, such as a security exposure.

A finding that shows shipped code, a shipped test or shipped text wrong stays ADDRESS. This rule does not reintroduce that class-wide deferral. That record's open part, about fixes that add a mechanism, a test family or prose, stays open.

## Trade-off of item 13's per-control unit

- With one deny test per control, deleting the arm that closes one of a control's further bypass paths can leave every test passing.
- The one deny test need only show that the caller is rejected, so a later change that writes before it rejects can leave every test passing. When that test claims only the rejection, a finding that asks it to check for the write is DEFER if the orchestrator does not count the rejected call as typical use, even when the write is a security exposure.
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
- A borderline typical-use ADDRESS that the covered-use condition does not reach stays ADDRESS unless the orchestrator concedes the disposition challenge's flip.
- A change whose purpose is a rare-state or I/O-error path keeps that path's test only when the orchestrator counts the path's own trigger as typical use, since no checklist item asks for a test of new behavior in general.
- Reviewers keep raising per-arm findings, and each costs a DEFER row.
- Unless the orchestrator reads a gate, hook or marker check as a control item 13 covers, a deny arm only a forged, stale or hand-written entry reaches is DEFER. Deleting that arm can then leave every test passing. The enforcement-invariant bar fires on a diff that opens a path once a review round notices it.
- Checklist item 10 in `code-review/parts/CHECKLIST.md` carries a typical-use condition, so naming the item does not make an additive finding ADDRESS unless the orchestrator counts as typical use the case or setup that breaks the limitation the finding would document, such as a memory-limited container the code ignores by design.
  - Such a limitation reaches a PR body's deferred-findings table, or the findings `/review-pr` posts, only when a reviewer raised it, since item 10 does not ask the orchestrator to raise it.
  - The orchestrator's own pass can miss a deployment or environment assumption that typical use does break, since nothing in item 10 points the orchestrator at one, such as single tenancy.
- Whether a test or check covers "what the change does there", or only a detail of it, is a judgment.
- A wrong detail or an unwanted extra effect on a covered use can regress with CI green, outside the covered-use condition's exceptions. That includes a payload, call argument or response field that `test-conventions/SKILL.md` § "What each test layer should verify" asks a test to check. It also includes a way around a gate or marker check that is neither a security exposure nor a loss that cannot be undone, such as a commit that skips its review.
- A fix that adds doc coverage is outside the covered-use condition, so a real use alone can still support ADDRESS.
- A covered-use DEFER at a site an earlier verdict settled still takes the contradiction route's consult or stop, unless it carries.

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
- Requiring the rationale to name an ordinary edit that would break the behavior: a reviewer can nearly always name one.
- Fixing only checklist items and seen failures: new behavior with no test would go unfixed.
- Defining coverage as covering "the use's main result": the same finding could go either way by how the use was named.
- Exempting DEFER rows from the contradiction route: that is a separate change to when the engineer is stopped.

## Sources

- `claude-skills/skills/code-review/parts/DISPOSITION.md` — Finding disposition
- `claude-skills/skills/code-review/parts/CHECKLIST.md` — checklist item 13
- [finding-disposition-by-review-surface.md](finding-disposition-by-review-surface.md) — the ADDRESS default this rule narrows for coverage additions, and the rule that size is not a disposition axis, which stands
- [defect-class-exit-rule.md](defect-class-exit-rule.md) — the class-wide deferral this rule does not reintroduce
