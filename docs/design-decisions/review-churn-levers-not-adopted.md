# No repo change for review-loop churn from the cross-branch ledger reads

*2026-12-14.*

Review churn, `/code-review` rounds on one branch that keep raising findings, is a property of the loop on long branches. A set of cross-branch reads of the review ledgers found no single cause the repository can fix. This record lists what was tried, so the same question is not asked again.

## What was asked

Churn showed up on a single branch clearly enough to look like a fixable defect. The question was whether it has an upstream cause, either defects the code's author introduces or incorrect findings the reviewers raise, that a repo change could remove. A change needed support from more than one branch.

## What was tried, and why none was adopted

The reads ran on 2026-12-14 over the unfiltered review-ledger directory. Their scripts and labels were scratch and are not committed. Each read after the first set its bar before running.

- **Replaying a branch's review rounds to catch churn early.** Dropped as unnecessary, because the early-churn question can be put to the ledger alone.
- **Early churn signals.** These were a check that an ADDRESS row has a matching edit, claim-quality signals inside the loop, an earlier comment-discipline pass, and round count as a metric. An architect consult advised building none of them. The round-cap consult and its stop already exist, and the proxies measured showed no sign a change would help.
- **Closed-list warning in plans and comments.** Declined in [No review signal for closed lists of misses in plans and comments](enumerated-list-signal-not-adopted.md).
- **Author-side lever.** The idea was to make `code-writer` the default route for review fixes and dictated prose. The reads do not show that `code-writer` introduces more defects. Within branches that used both `code-writer` and inline authoring, `code-writer` rounds drew more findings. The limits on that comparison:
  - Diff size was not controlled, and the orchestrator may hand larger work to `code-writer`.
  - The `authoring_agent` label is self-declared, and the ledger cannot say which agent wrote which lines.
  - The `mixed` label attributes to neither agent.
  - Round 1 could not be compared at all.
- **Reviewer-side error.** The proxies for incorrect reviewer findings showed no sign that reviewer error drives churn. The challenge-flip proxy is weak evidence.
- **A skipped stop-and-ask after a second `noise` consult.** Counting ledger STOP rows suggested branches skipped it. Transcripts of a sample contradicted that: the question had been asked. The gap is in the ledger's record of the stop, not in the stop. `claude-skills/skills/code-review/SKILL.md` § "Review-narrative ledger" records this stop as a STOP row. STOP rows began at ledger schema version 7, so a round logged under an earlier version cannot carry one.
- **The comment-discipline reviewer driving late churn.** An earlier look suggested it. Across the ledger its share of findings rises as rounds accumulate. Its share of late SETTLED rows did not meet the bar set before that read ran. Its share of within-branch growth did not meet that bar either. The ledger had no pass kind, so the deferral in [`comment-discipline-reviewer` deferred to `ready-for-review`'s cumulative pass](comment-discipline-reviewer-deferred-to-cumulative-pass.md) could not be tested.
- **A tighter stopping rule.** A cap on rounds, or stopping at the first clean round. A clean round is not a reliable stop; see [Does a clean round predict a clean next round?](../case-studies/review-loop-late-findings.md#does-a-clean-round-predict-a-clean-next-round) in the review-loop case study. A cap would also drop findings that were later fixed. Whether that trade is worth it depends on what a late finding is worth, which the ledger cannot say.

## What the reads did show

- Findings per round plateau after the early rounds and do not decay toward zero.
- Late findings still lead to fixes.
- The share of findings kept by an engineer decision rises in late rounds. No single reviewer accounts for it alone.
- The round-cap consult fires on long branches, and the plateau persists.

## Revisit trigger

Reopen this when one of these holds:

- Enough ledger rows carry `pass_kind` (schema version 8) to compare cumulative passes with per-commit rounds. That comparison would test where the comment-discipline reviewer's late share comes from.
- The ledger gains a record of which agent wrote which lines, or of whether a fix changed code or prose. The agent record would remove the author-side lever's limit on attributing lines to an agent.

A fresh read must follow these constraints:

- Set the bar before the read runs.
- Do not read a missing STOP row as a skipped stop without that round's transcript.

## Sources

- `docs/private-project-redaction.md` § "Pooled review-ledger ratios" is why this record gives no figures. The reads were not checked for one ledger file supplying more than half of a denominator. So the record states no ratio, count or bound on a share, only the direction of each trend.
- [No review signal for closed lists of misses in plans and comments](enumerated-list-signal-not-adopted.md), the earlier measurement from the same ledgers.
- [Decline parts 1, 2 and 4 of the defect-class exit rule for the `/code-review` fix loop](defect-class-exit-rule.md), the earlier decision about the fix loop's exit.
