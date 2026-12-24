# A sixth DEFER criterion covers prose the reader already has

*2026-12-21.*

`claude-skills/skills/code-review/SKILL.md`'s closed DEFER list is canonical for the rule. This record states why a sixth criterion exists and why it is not the declined [defect-class exit rule](defect-class-exit-rule.md).

## Why

A hand-marked sample of past findings, read privately by the owner, showed review rounds spent on findings the owner would not fix in that PR. One kind asked a text to state what its reader already had. Fixing it would break the repo's own prose rules. No closed-list criterion fit it, so the default ADDRESS applied. The record states direction only: no counts, item text or per-project detail publish, because the sample came from private engagement findings.

## Why this shape

- It is one deny-list entry with evidence per finding, and ADDRESS stays the default. The declined exit rule was an allow-list: fix only three classes and defer the rest.
- The criterion's conditions are in `claude-skills/skills/code-review/SKILL.md` § "Finding disposition". Its required quote is the evidence per finding, as the `declared:` quote is for criterion 3.
- Its exclusions follow the four findings that the exit rule would have skipped and the owner wanted fixed, listed in `docs/design-decisions/defect-class-exit-rule.md` § "What the hand check found".
- Duplication stays ADDRESS, by the owner's choice.
- Size and merge-blocking severity are not disposition axes, per the "Small" / "quick" / "cosmetic" / "non-blocking" / "advisory" bullet in `claude-skills/skills/code-review/SKILL.md` § "Finding disposition". A criterion that genuinely applies overrides that file's "Informational only" / "FYI" bullet.

## What it does not do

- It adds no clause for threat-model findings. It is not known whether criteria 3 and 5 reach them. That is measured first.
- It does not cover findings that rest only on small harm. Covering them would defer a real but minor defect, so the criterion stays out of that ground.
- It does not make the rows invisible. A deferred row still renders in the PR body, and a repeat at the same unchanged site carries without a stop.

## Check before relying on it

The challenge step is the backstop against a lenient reading of "the reader already has it". The ledger checks only the criterion's name. The test is a replay of past challenge prompts under the closed list without criterion 6 and under the closed list with it. Stop if the list with criterion 6 defers any finding the owner wants fixed. Stop if the list without criterion 6 defers about as many rows as the list with it. Both stops are set before the run.

The replay's outputs follow `docs/private-project-redaction.md` § "A wider corpus goes to the owner, never into a public artifact".
