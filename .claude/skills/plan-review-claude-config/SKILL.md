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

Before dispositioning a finding against a `hook-class: gate` hook, read `docs/hooks.md` § "Threat-model tiers". That section decides whether the finding is a defect in the gate and, when it is not, whether the gap is recorded.

- Non-gate hooks get no disposition change from this section.
- A finding against shared library code is dispositioned as a finding against each gate that calls it, and is waived or routed only when that holds for every one of them.
- A helper that a non-gate script also calls, directly or through a library, or that no gate calls, gets no waiver.

For a gate finding:

- Ask first whether the finding is a per-vector gap or a genuinely-lax failure. A per-vector gap needs a shape a cooperative agent would never emit, against a gate whose tier line is present but omits `untrusted-input`, or a spelling that section's ordinary-spelling rule waives at any tier. A genuinely-lax failure is the gate's rule failing on a shape a cooperative agent does emit. That section's `cooperative` bullet and its mis-parse paragraph draw the line. A genuinely-lax failure stays under the base rules unless it is already in that section's closed existing-debt set.
- A regression, as that section defines it, stays an enforcement-invariant finding under the fix-or-ask rule at every tier, including a shape the plan newly admits. No recording step changes that.
- A finding against a gate whose tier line lists `untrusted-input` stays under the base rules unless that section's ordinary-spelling rule waives it. The same holds for a finding against a gate that another gate's header names as its backstop against evasion.
- Any other finding that section waives or routes is not an enforcement-invariant finding under the fix-or-ask rule. It still appears in the output and does not block the verdict.
  - A waived shape gets no recording step, and no finding asks for one.
  - When the plan names no step recording a routed shape, the verdict's change list adds one step that records every routed shape this review surfaced in one line of the gate's header Known-gaps section. The step creates the section when the header has none.
- For a gate, S1's bypass-vector enumeration and S2's defense in depth cover every regression and otherwise only the shapes its tier treats as defects.
- A finding that section does not explicitly waive or route stays under the base rules.
