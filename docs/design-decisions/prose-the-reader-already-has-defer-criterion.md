# A sixth DEFER criterion covers prose the reader already has

*2026-12-21.*

`claude-skills/skills/code-review/SKILL.md`'s closed DEFER list is canonical for the rule. This record states why a sixth criterion exists and why it is not the declined [defect-class exit rule](defect-class-exit-rule.md).

## Why

A hand-marked sample of past findings, read privately by the owner, showed review rounds spent on findings the owner would not fix in that PR. One recurring kind asked a text to state what its reader already had. Fixing it would break the repo's own prose rules. No closed-list criterion fit it, so the default ADDRESS applied. The record states direction only: no counts, item text or per-project detail publish, because the sample came from private engagement findings.

## Why this shape

- It is one deny-list entry with evidence per finding, and ADDRESS stays the default. The declined exit rule was an allow-list: fix only three classes and defer the rest.
- The rationale must quote lines that already give the content, and a reader of only those lines would write the requested text. The quote is the evidence, as the `declared:` quote is for criteria 3 and 5.
- Each excluded shape comes from this repo's own record of what the exit rule missed. A fix that splits, dedupes or deletes, a finding that a line is false, stale or ambiguous, and text another rule requires at that site all stay ADDRESS.
- Duplication stays ADDRESS, by the owner's choice.
- Line 414's "small / cosmetic / non-blocking" bullet is unchanged. Size and merge-blocking severity remain non-axes. Line 410 already lets a criterion that genuinely applies override an invalid-rationale bullet.

## What it does not do

- It adds no clause for threat-model findings. Criterion 5's "never shown to fire" text landed after the sampled reviews, so the sample cannot show whether criteria 3 and 5 now reach them. That is measured first.
- It does not cover findings that rest only on small harm. A real but minor defect would be deferred with them.
- It does not make the rows invisible. A deferred row still renders in the PR body, and a repeat at the same unchanged site carries without a stop.

## Check before relying on it

The challenge step is the backstop against a lenient reading of "the reader already has it". The ledger checks only the criterion's name. A replay of past challenge prompts under the old and new wording is the test, with these stops set before the run: stop if the new text defers any finding the owner marked a fix, and stop if the current text defers about as many rows as the new text.
