# Why a review loop keeps finding things: a 33-round branch and a blind finding classification

*Part of the [claude-config case studies](../case-studies.md). 2026-12-12.*

**The problem.** The `select-tests-rule-narrowing` branch (PR 1709) took 33 review-ledger rounds between 2026-12-06 and 2026-12-12. The engineer expected it to cost about a third as much (quoted in Sources). The question was why a straightforward change needed so many. Behind it sat three narrower questions: why the first draft carried the defects, why a second pass did not catch them, and why fresh reviewers raised different findings on the same bytes.

**Scope of the figures.** Counts about this one branch come from its own ledger and review records. The class shares, labeler agreement and CLEAN-followed-by-findings shares are pooled ratios read on 2026-12-12 from one account's unfiltered ledger directory. The corpus is the ledger files in the ledger directory after the retention sweep on the run date. The ratios are published as `docs/private-project-redaction.md` § "Pooled review-ledger ratios" allows, and this record gives no count or split by repository for them.

**Short answer.**

- **No single cause explains the 33 rounds.** One design choice drove about a third of the findings. Two further mechanisms, fix chains and low recall per pass, ran alongside it and overlap it.
- **The design choice was in the plan.** The plan prescribed an enumerated "Gaps" comment, a list of the shapes a heuristic scan misses, and plan review passed it. An enumerated list of misses can be falsified indefinitely, so each reviewer found another omission. Rewording the list added new claims for the next reviewer to falsify.
- **The two further mechanisms were fix chains and low recall per pass.** 28 of the 63 findings came from staged rounds. 24 of those 28 were on fix deltas (fix chains). 35 came from cumulative passes (low recall per pass). The replay below covers the 29 findings from the third cumulative pass onward. Most of its placeable findings fall outside the lines changed since the previous cumulative pass, mostly on text an earlier cumulative pass had already read (see "Replay of the late findings"). Both groups overlap the Gaps cluster.
- **The evidence does not support capping cumulative passes.** Late findings fall inside and outside the lines each pass changed, and the ones outside include real defects. See "Replay of the late findings".
- **In a blind sample, claim-accuracy findings are the largest class (about 38%) and real defects about 11%.** Neither separates long reviews from mid-length ones. See "Blind classification".

## Findings on this branch

All of these come from this branch's own ledger and review records, read by hand, so the counts are manual, not instrument output.

- **Volume.** The ledger holds 33 rounds and 63 dispositioned findings: 45 ADDRESS, 12 SETTLED, 6 DEFER.
- **The Gaps cluster.** About 20 of the 63 concerned the Gaps comment or the wording of the audit's guarantee around it. It is the largest single cluster, not a majority.
  - Rounds 3, 4 and 15 to 17 were fix-generated.
  - Rounds 8, 14 and 21 were independent omissions on old text.
  - Round 11 was a false positive that a probe refuted.

  The engineer's choice of non-exhaustive wording in round 14 turned ADDRESS rows into SETTLED ones and stopped fix churn. Later rounds still raised the sibling comment.
- **No second look until round 8.** Rounds 2 to 7 were one `staff-sdet` lane on staged deltas, or CLEAN rounds with no reviewers. The first whole-diff, multi-lane review ran in round 8 and found a memory problem no earlier round had.
- **A real defect sat unseen for three cumulative passes.** One test file was in the non-reader list from the first commit and survived cumulative passes in rounds 8, 11 and 14. Round 21 found it.
- **Fixes add surface.** Nearly every ADDRESS rationale reads "add a case", "pin it" or "name it". Part 3 of `docs/design-decisions/defect-class-exit-rule.md` would make a fix that adds a mechanism, a test family or prose a design question, and that decision never evaluated this pattern.
- **Reviewer inputs differ every round.** Staged passes are narrowed and cumulative passes are not. The orchestrator writes a different question for each spawn. The ledger digest handed to a reviewer carries only DEFER and SETTLED rows, so a reviewer cannot see that an ADDRESS fix removed a line on purpose. One removed line was re-raised in rounds 8 and 11 until a probe settled it.
- **The prose reviewer runs late by design.** `comment-discipline-reviewer` does not spawn on a staged-diff pass. It ran only in rounds 8, 11, 14, 21, 31 and 33, all cumulative. Prose-accuracy findings still appeared earlier, from `staff-sdet`.

## Replay of the late findings

The replay labels each round cumulative or staged from the ledger's `reviewed_head` and `reviewed_tree` fields. A round is cumulative when it reviews a new commit whose tree equals the previous round's tree. The ledger has no field for pass kind, so the label is inferred.

It then checks each finding from the third cumulative pass onward (29 findings across rounds 14 to 33) against `git diff -U0` between consecutive cumulative trees:

- **Inside the changed lines:** 7 of 29 (24%).
- **Outside the changed lines:** 14 of 29 (48%), or 17 of 29 (59%) in an independent recount that also counted cited files with no change at all.
- **Unplaceable:** 8, or 5 in the recount. Most have no line number in the cited source.
- **Excluding the unplaceable findings**, 14 of 21 (67%) fall outside, or 17 of 24 (71%) in the recount.
- **The outside findings were not noise.** About half were ADDRESS, and they include the finding that the audit parsed each test module three times at about 18 s.

Against the proposed thresholds below, outside is under the 80% a cap would need on every denominator, and inside is far under the 60% that points to fix size. The branch is one data point, and "outside" mostly means code earlier passes had already read.

## Reviewer repeatability

A six-spawn probe re-ran three reviewer lanes twice on the merged, unchanged diff.

- **`staff-platform-engineer`:** no findings in either run.
- **`staff-sdet`:** both runs raised the same new FYI, that a citation test never asserted its parsed path sits under `docs/`.
- **`comment-discipline-reviewer`:** none in one run and two in the other, one of them re-raising a comment settled in round 31. This lane is confounded. The second run's file says the ledger and disposition files were not consulted, and the first lists the prior rows it matched.

The probe therefore shows fresh reviewers raising new findings on identical bytes, and shows convergence under identical prompts in two of three lanes. It does not show that reviewer sampling alone explains the long loop.

## Blind classification

A stratified random sample of review findings was classified blind by two labelers, a Sonnet agent and a Fable agent, each seeing only the finding text, its recorded rationale, its disposition and the base name of the cited file. Categories were fixed in advance: real defect, claim-accuracy (a comment, doc or test name that states something false or overstated while the code behaves correctly), test gap, style or structure, process or scope, and other. The sample drew findings from both reviews of 20 or more rounds and reviews of 8 to 14 rounds.

| Class | Share of sample (first labeler) | Second labeler |
|---|---|---|
| Claim-accuracy | about 38% | about 38% |
| Test gap | about 25% | about 25% |
| Style or structure | about 18% | about 20% |
| Real defect | about 11% | about 13% |
| Process or scope | about 4% | about 3% |
| Other | about 4% | about 3% |

Pooled read of the unfiltered ledger directory, 2026-12-12.

The two labelers agreed on 93% of findings, Cohen's kappa 0.90.

On the first labeler, the split between the two groups of reviews is:

| Class | Reviews of 20 or more rounds | Reviews of 8 to 14 rounds |
|---|---|---|
| Claim-accuracy | 32% | 43% |
| Test gap | 27% | 23% |
| Style or structure | 23% | 13% |
| Real defect | 10% | 12% |

Pooled read of the unfiltered ledger directory, 2026-12-12.

**Reading it.** Claim-accuracy is the largest class in both groups, so it is a steady cost on every review, not what makes a few of them long. Style or structure rises most in the long group, and test gap rises a little. The sample is small enough that I read the split as direction only, not as a measured difference. The long reviews' late rounds also contain real defects, so a rule that drops late findings would drop some of them.

## Does a clean round predict a clean next round?

Over reviews of 8 or more rounds in the unfiltered ledger directory, read on 2026-12-12:

- **About 83% of CLEAN rounds were followed by a round that raised findings.**
- **About 66% of those reviews ended with findings,** not with a clean round.
- **In about 88% of CLEAN rounds followed by a round on an identical tree, the next round raised findings.**

**Confound.** Review scope differs between rounds on one tree. A staged-diff pass is narrowed and the cumulative pass after it is not, so the last figure partly measures the scope change and not reviewer instability alone. The probe above, which held scope and input fixed, is the cleaner evidence.

## What this supports, and what it doesn't

- **No cap on cumulative passes, no delta-only review and no severity bar on this evidence.** The replay shows late findings outside the changed lines, some of them real defects. Both recorded decisions, `docs/design-decisions/defect-class-exit-rule.md` and `docs/design-decisions/cumulative-review-exempts-no-finding-class.md`, keep every finding class in scope, and nothing measured here reverses them.
- **Cheap changes that reduce finding creation, not findings addressed, remain candidates:** show reviewers the items earlier fixes removed on purpose, and have plan review reject an enumerated-incompleteness claim unless an executed case backs it. Neither was shipped from this record. A keyword-proxy scan of other branches' ledgers found the enumerated pattern rare outside this branch, so neither is justified from one branch alone (Sources names the scan).
- **The deciding data does not exist yet.** The ledger has no `pass_kind` or `review_base` field, so every inside-or-outside label above is inferred. PR 1571 (branch `GH-1533/ledger-pass-kind`), open as of 2026-12-12, proposes adding `pass_kind`.

## Revisit trigger

Re-run the inside-or-outside split over at least 20 branches once the ledger records `pass_kind` and `review_base`, taking findings from the third cumulative pass onward. These readings are a judgment, not derived from any recorded result:

- **Cap cumulative passes** only if 80% or more of those findings fall outside the lines changed since the previous pass, and a blind check by the engineer marks at most 10% of 30 or more such findings must-fix.
- **No change** if the engineer marks 25% or more must-fix.
- **Fix size is the lever, not a cap,** if 60% or more fall inside the changed lines.

## Sources

- **This branch's ledger and records.** `review-ledger.sh show` output and the disposition records under `agent-reviews/`, both gitignored and local to the author. The replay used `git diff -U0` between the trees the ledger records. The six probe files were written under the same directory. The mechanism counts (28 staged and 35 cumulative findings, 24 of the staged on fix deltas) are manual counts from a reviewer's read of those records.
- **Blind classification and CLEAN-followed-by-findings figures.** One-off scripts, not committed, read every ledger file in one account's unfiltered ledger directory. The classification drew its stratified random sample from the ledgers of 20 or more rounds and of 8 to 14 rounds. The CLEAN-followed-by-findings figures read the ledgers of 8 or more rounds. Both ran on 2026-12-12, and the sample and labels are not published. A check run in the same scripts on that date found that no ledger file supplied more than half of the denominator of any published ratio, in any stratum.
- **Composition check.** The check in `docs/private-project-redaction.md` § "New figures against the grandfathered set". From the pooled read, this case study publishes only ratios, with no count and no denominator. A reader therefore has no path to subtract one of those ratios from a grandfathered figure.
- **A keyword-proxy scan** of the same ledger directory looked for findings that pair an accuracy claim with an enumeration. It is a crude proxy, so it only supports "rare outside this branch". No figure from it is published.
- **`claude-skills/skills/code-review/SKILL.md`.** Step 0.6 and its `code-review-comment-row-deferred` rule, for the staged-pass deferral.
- **[`review-loop-cost-forensics.md`](review-loop-cost-forensics.md).** The earlier study of per-PR review cost, whose baseline this record does not repeat.
- **PR 1571.** Its state and branch name were read with `gh pr view 1571` on 2026-12-12.
- **The engineer's expectation.** On 2026-12-12 the engineer typed: "I'd expect it to have cost 1/3 as much."
