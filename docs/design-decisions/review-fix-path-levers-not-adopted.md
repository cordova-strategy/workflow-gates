# No change to `code-writer`, `plan-architect` or the dispatch rules to cut fix-induced review rounds

*2026-12-19.*

A follow-up read of review ledgers and fix transcripts found no change to `code-writer`, `plan-architect` or the fix-dispatch rules that cuts review rounds without lowering review quality, so none is made. This record covers the levers tried on the fix path. [No repo change for review-loop churn from the cross-branch ledger reads](review-churn-levers-not-adopted.md) records the earlier cross-branch reads, the closed-list warning, the early comment-discipline pass and the stopping-rule candidates, and this record does not repeat them.

## Why it was asked

The engineer's priority, in their words, was "getting number of review rounds down without reducing quality". The earlier record found no single cause the repository can fix. This read asked a narrower question: when a fix is followed by another round with findings on the fix's own lines, who made the fix, and could a rule on that path have prevented the finding?

## What was examined

The read sampled next-round findings that cite lines the preceding fix touched. For each, it read the fix transcript to see who made the edit, what the writer's return said it checked, and whether the parent acted on its Still-uncertain entries. It then re-read subsets of those findings against the dispatch prompt, the earlier finding and the added text.

The scripts, samples and labels were scratch and are not committed. Labels came from model labelers, one per sample, so each is a judgment and good for direction only. This record states each result as a direction only, because `docs/private-project-redaction.md` § "A wider corpus goes to the owner, never into a public artifact" bars publishing a total, rate, share, count or bounded range from a read of this kind.

## What the evidence showed

- **Some findings on a fix's lines were not fix-induced.** The defect was in text that predated the fix. A fresh pass raises old defects, which is quality the loop is built to keep.
- **Next-round findings sat off the fix's lines, and they were real.**
- **Fix-induced findings came from these sources:**
  - New text a `code-writer` had added.
  - Points the writer's return never mentioned.
  - Still-uncertain entries the parent did not act on.
- Where a writer's return named what it had checked against and the finding still held, the check was insufficient, not missing.
- Some fixes did not go through `code-writer` at all, such as plan edits.
- **Fix size drove later findings more than fix type did.** A fix that deleted or narrowed text did not draw fewer later findings on its own lines than one that added text, once size was held roughly constant. What difference showed shrank under that control.
- **Narrowing or pointing to a canonical site would not have closed every fix-induced prose finding.** Where the fact had to be stated, or the fix was test or code logic, narrowing would have lost something a reader needs.

## Levers declined

- **A self-check on `plan-architect` revisions, or skipping review of already-approved plan lines.** An `authoring_agent` value of `unknown` means the author could not be determined, not that `plan-architect` wrote the edit. Unchanged approved plan lines drew findings that matter.
- **Requiring evidence for each "checked" claim in `code-writer`'s self-review, and listing factual clauses before review.**
  - Evidence cannot show a check was sufficient.
  - `code-writer.md` already requires claim checks.
  - The edit would add another layer, and its fallback is the Still-uncertain channel the parent does not reliably act on.
- **Widening the parent's rule on Still-uncertain entries to cover "could not verify" items.** It would reach few findings. In the read, the unacted entries mostly fell under the existing rule in `subagent-delegation/SKILL.md` § "Implementation work → `code-writer`", so the gap is compliance, not wording.
- **A sentence in `subagent-delegation/SKILL.md` letting the writer close a finding by narrowing it.**
  - The writer never loads that skill.
  - `code-review/SKILL.md` § "Output format" already states the form of a prose fix and of a fix for prose that restates the code.
  - Deleting could also close a finding by hiding a real defect.
  - `docs/cost-levers-considered.md` records this family's `code-writer` form in its row "Steering review fixes away from fix-written churn" as "Deferred for more data (measured)".
- **Tightening that `code-review` rule so a wrong or unsourced claim defaults to delete-or-narrow.**
  - The fix-size result under "What the evidence showed" does not support it.
  - The 2026-10-24 follow-up paragraph under the row "Steering review fixes away from fix-written churn" adopted the suggested-fix-wording form by judgment, and this record declines tightening it further.
- **Reviewing only what a fix changed in rounds after a fix.** The result under "What the evidence showed" that next-round findings sat off the fix's lines argues against it.

## One lever not adopted

Reviewing only the lines changed since the last full pass, in later cumulative passes of a branch's `/ready-for-review` run, stays unadopted. It is close to the row "Narrowing `ready-for-review`'s cumulative pass to the increment since the last clean review" in `docs/cost-levers-considered.md`, recorded as "Not pursued (measured)", and to the "no delta-only review" conclusion in `docs/case-studies/review-loop-late-findings.md` § "What this supports, and what it doesn't". This record reverses neither. It differs from the stopping-rule candidates in the earlier record, because it keeps every pass (see [Does a clean round predict a clean next round?](../case-studies/review-loop-late-findings.md#does-a-clean-round-predict-a-clean-next-round)) and narrows only what later full passes re-read.

- **For it:**
  - A later full pass can re-find text an earlier full pass already read.
  - A labeled sample of the findings on lines unchanged since the earlier full pass pointed toward the lever.
- **Against it:**
  - The false doc, comment and plan statements in that sample were real, and some persisted to the later tree.
  - The late-findings case study found that late findings fall both inside and outside the changed lines, and the ones outside include real defects.

## What the evidence cannot show

- **No quality guard exists.** The ledger has no severity or defect-class field, and a row written before schema version 8 has no `pass_kind`. Any lever that reviews less looks like a win on round count, and the data cannot show what it would drop.
- **The ledger window is short and favors long-running branches.** The ledger sweep removes a branch's whole ledger file at least 30 days after its last append.
- **Attribution is approximate.** Which agent made a fix, and whether a fix introduced a defect or exposed an old one, came from reading transcripts and diffs. The splits between wrong "checked" claims and unmentioned points rested on keyword matching.
- **Round counts alone mislead.** A round disappears only when every finding in it does, so a share of findings is not a share of rounds saved.

## Revisit trigger

Reopen the unadopted lever when both hold:

- every ledger row records its `pass_kind`, so a full pass no longer has to be inferred from the tree;
- a replay over rows that record `pass_kind` places each finding of a later cumulative pass inside or outside the lines changed since the prior cumulative pass, and a blind labeling of the outside findings, by two labelers or the engineer's must-fix check, shows which of them matter.

A severity or defect-class tag on ledger rows does not meet the second condition. It scores findings a full pass already made, so it cannot show which of them a narrower pass would have missed, and a tag set by the agent that dispositions the row is a single unblinded labeler.

This does not replace the trigger in `docs/case-studies/review-loop-late-findings.md` § "Revisit trigger".

Where a declined lever's bullet names a row in `docs/cost-levers-considered.md`, that row's reopening conditions govern it. Reopen any other declined lever when either holds:

- a later measurement shows a clear effect on a fix's own added lines, scored by one rule across every fix type;
- a finding class appears that the existing rules do not already cover.

## Sources

- [`review-churn-levers-not-adopted.md`](review-churn-levers-not-adopted.md), the earlier cross-branch record this one extends.
- [`docs/case-studies/review-loop-late-findings.md`](../case-studies/review-loop-late-findings.md), the single-branch study and its replay of late findings.
- [`docs/cost-levers-considered.md`](../cost-levers-considered.md), the verdicts on narrowing the cumulative pass and on steering review fixes away from fix-written churn.
- `docs/private-project-redaction.md` § "A wider corpus goes to the owner, never into a public artifact", the reason this record states each result as a direction only.
