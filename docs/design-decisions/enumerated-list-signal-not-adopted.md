# No review signal for closed lists of misses in plans and comments

*2026-12-14.*

Plan review and code review do not warn when a plan or a code comment names a closed list of misses, gaps or exclusions. The review ledgers do not show that such a list, rather than the file it sits in, draws more repeat findings.

This declines the broad warning. It does not decide the narrower candidate [the case study](../case-studies/review-loop-late-findings.md) names, that plan review reject an enumerated-incompleteness claim unless an executed case backs it. That candidate stays open.

## Why it was proposed

The case study found one branch where an enumerated "Gaps" comment, prescribed by a plan that plan review passed, accounted for about a third of its findings. Rewording the comment to non-exhaustive wording stopped the fix churn. The candidate signal would have said that a closed list in prose means either the foundation is wrong or the prose should be deleted or reworded.

The case study says neither candidate it names is justified from one branch alone. This decision therefore waited on other branches' review ledgers.

## What was measured

The measurement ran on 2026-12-14 over review ledgers. Its scripts and labels were scratch and are not committed. Each pass corrected a flaw in the one before:

1. A keyword search for list and omission words was too coarse to separate prescribed lists from ordinary findings, and branch size confounded it.
2. A regex classifier for "the finding says a claim in the text is false" was imprecise on a hand-read sample. It found no excess recurrence over a within-branch label shuffle.
3. A hand-labeled comparison showed a large gap in later omission findings. It did not survive a uniform recurrence rule, because the two arms had been scored by different rules, by a non-blind reader, over different file types. A mechanical check on the same labels, and a blind rerun over a fresh random sample, found no excess either. Both used one rule for every category, and the rule counted any later finding near the same site, so it mostly measured file traffic.
4. A pilot and then a full run replaced that rule with a claim-level outcome, scored by labelers who saw finding text only: does a later finding say the same claim is still wrong? For a closed list, that means another missing or wrong member of the same list. A second labeler re-labeled every closed-list candidate, and only agreed labels counted. Findings on closed lists were re-found somewhat more often than other false claims. The gap was small, and the stratified odds ratio's interval included no effect.

A list-specific signal needed all of these: a re-found rate of at least 30% with a lower bound of at least 20%, at least 8 contributing branches with none above 20% of them, and a gap over other false claims of at least 10 points with an interval that excluded zero. These bars were set in the session before the final pass ran, and no plan file records them. The gap fell short of the 10-point bar. The outcome supported at most a general false-claim signal, which nobody proposed.

## What the evidence cannot show

- Closed-list findings concentrate in docs, plans and comments, so file type and review traffic confound the raw difference.
- The ledger records that a reviewer found an omission. It does not record whether the author prescribed the list or the list already existed. The claim that a plan's prescription causes churn is untested here.
- The ledger has no field naming which claim a finding corrects. The same-claim outcome needed a labeler reading text, and the labels were a judgment call.

## Why not ship it anyway

Enum values, flag sets and step lists are closed, common and often correct, and the measurement did not estimate how often a warning would fire on them. Rewording a list as non-exhaustive, the change the case study records, needs no signal to apply. A signal adds findings to the loop it aims to shorten, and the measured benefit could not be told apart from none.

## Revisit trigger

Reopen this if the ledger gains a field that names the claim a finding corrects, so the same-claim outcome is measurable without a labeler. Reopen it too if a later measurement shows a clear gap over other false claims, scored by one rule across both arms. That measurement goes to the owner privately, per `docs/private-project-redaction.md` § "Pooled review-ledger ratios".

## Sources

- [`docs/case-studies/review-loop-late-findings.md`](../case-studies/review-loop-late-findings.md), the single-branch observation this decision tests.
- `docs/private-project-redaction.md` § "Pooled review-ledger ratios", the reason this record gives no count, denominator, split or per-account figure.
