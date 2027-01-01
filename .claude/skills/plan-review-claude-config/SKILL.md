---
name: plan-review-claude-config
description: Project-specific layer for /plan-review, loaded only when reviewing plans in the claude-config repo itself.
disable-model-invocation: true
---

## User surface (Step 4, question 1)

Evaluate with every stow user, not only the session owner, as the audience; see `.claude/rules/plan-files.md` § "Plans in this repo affect all stow users" for the framing.
Weight finding severity accordingly. Wide distribution does not by itself
raise the threat model — a local CLI run by many people is still not
externally reachable. The redaction obligation is unchanged either way; see
root `CLAUDE.md`'s "Redact private-project-identifying content" section for what
a plan file itself may and may not contain.

## Gate threat-model tiers (Domain: Security; Output format)

Before judging a finding against a `hook-class: gate` hook or a helper one sources, read `docs/hooks.md` § "Threat-model tiers".

- **Waived, or already in the existing-debt set:** not an enforcement-invariant finding, so it does not block the verdict and adds no recording step.
- **Regression, including a shape the plan newly admits:** the fix-or-ask rule, at every tier.
- **Anything else, or unclear:** the base rules.
- S1 and S2 ask a gate to cover only regressions and the shapes its tier treats as defects.
