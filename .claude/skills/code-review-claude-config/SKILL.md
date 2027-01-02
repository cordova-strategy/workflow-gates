---
name: code-review-claude-config
description: Project-specific layer for /code-review, loaded only when reviewing changes in the claude-config repo itself.
disable-model-invocation: true
---

## Base checklist addition

P1. **Private-corpus provenance** — Flag any measurement, example, log excerpt,
or command output the diff adds whose only known source is private engagement
material. See CLAUDE.md's "Also redact structural fingerprints and
provenance" rule and `docs/private-project-redaction.md` § "Publishing a tooling measurement" for the publication bar. A figure
decomposed by project, account, or engagement is a P1 finding on sight.
So is any of:

- a figure computed over a corpus wider than this repository on one
  account, unless that section's own-history-count exemption covers it
  or the artifact cites the owner's timestamped authorization naming
  the exact figure and the command that produced it
- `--share-only` output in any artifact, regardless of dimensionality —
  it exists only to keep a wider corpus's raw absolutes out of the
  agent's own context, never to publish from
- `review-round-cost --pooled --show-withheld` output in any artifact — it is
  barred outright with no owner-authorization path; see
  `docs/transcript-analysis-review-rounds.md` § "review-round-cost"
- a figure citing no command, or citing one that cannot refuse a wider
  corpus, unless the artifact cites the owner's timestamped
  authorization naming the exact figure and the command that produced
  it
- a figure with its own calendar-time axis (per-week, per-month, or a
  two-point before/after split) drawn from a corpus wider than this
  repository on one account — barred regardless of authorization
- a count of how many accounts or declared config-dir roots exist
- a new figure that lets a reader subtract a previously-published
  pooled figure down to its non-this-repo remainder
- a diff that widens the scope of an auto-publishing script (for
  example, adding a flag to `pr-cost-section.sh` or loosening
  `cost-counts`'s hardcoded single root)
- a diff that weakens a scope refusal a publication instrument depends
  on
- a diff that weakens `review-round-cost --pooled`'s withholding floors (the
  count floor and the dominance-precision floor), its fail-closed stderr
  default (an unrecognized diagnostic stays withheld behind one fixed
  notice), its fixed set of conditional lines (a new data-dependent
  line, or a conditional line carrying a digit, a dollar amount, or a path),
  or the block's printed-content invariant (no dollar amount, raw count, or
  per-account, per-project, or per-branch split on any line, conditional or
  not)

Do not flag a pooled review-ledger ratio under the wider-corpus or no-command
bullets when it is published within the limits of `docs/private-project-redaction.md` § "Pooled review-ledger ratios", and only after checking the artifact against each limit of that section and naming them.

Give a rounded or generalized figure more scrutiny, not less. The five
always-on structural detectors already catch raw pastes, so what reaches
this item is disproportionately content already generalized enough to
clear them.

## Finding disposition addition

Before dispositioning a finding against a `hook-class: gate` hook or a helper one sources, read `docs/hooks.md` § "Threat-model tiers", which decides what kind of finding it is:

- **Waived, or already in the existing-debt set:** not an enforcement-invariant finding. DEFER under criterion 3, with the gate's tier line as the declared threat model. Record it nowhere in the repo.
- **Regression:** an enforcement-invariant finding at every tier, whatever records it.
- **Any other gap a cooperative agent can hit:** count how often agents have used the missed shape, as `plugins/claude-hook-review/skills/claude-hook-review/SKILL.md` § "9. Review checklist" says.
  - **A count from readable transcripts shows agents have neither used the command shape nor been told to, and no affected gate lists `untrusted-input` or claims in its header to deny it:** not an enforcement-invariant finding. DEFER under criterion 5. Record it nowhere in the repo.
  - **Otherwise:** never DEFER it. Fix it, or ask the engineer, giving the count and saying a keep with no limit makes it permanent existing debt. Handle the ask and the keep as the base contradiction-route rule does, then add a `--carry-forward` keep to the gate's one Known-gaps line.
- **Anything else, or unclear:** the base rules.
