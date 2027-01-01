# Sparse-findings sweep: simulated false-adopt and power rates of the precision sign-flip rule

## In plain terms

`calibrate` is the simulator in `evals/review_bench/calibrate.py`. It draws synthetic benchmark campaigns and reports how often the precision sign-flip rule adopts a new arm over the baseline. This report records six `calibrate` invocations, grouped into three sweeps, at k = 1 with both one-sided alphas 0.025 and 0.0125, at fixture counts from 6 to 126. Each invocation wrote one evidence file, and the files are published unedited.

- **Sweep (a)** is floor 0 at the default finding volume. A fixture can carry no findings in either arm.
- **Sweep (b)** is the control at floor 1. Every fixture carries at least one finding in each arm.
- **Sweep (c)** is floor 0 at a quarter of the default finding volume, a sparser regime than (a).

A false-adopt cell is a simulated campaign where the new arm is truly 5 points worse, the margin, and the rule adopts it anyway. A power cell is one where the two arms are truly equal, so adopting is correct, and the rate is how often the rule does.

What the sweeps show:

- **The question and the answer.**
  - The question was how many fixtures with findings the precision sign-flip rule needs. It was asked so the engineer can decide how many defects to curate.
  - The sweeps give no such number. No fixture count run, up to 126, reaches a power of 0.8 in any of the three sweeps, the floor-1 control included.
  - 0.8 is the power `n_min` is built for (see "`n_min` and the verdict floor").
  - False-adopt rates sit modestly above alpha in most cells of every sweep.
  - All of this is at k = 1 under `calibrate`'s invented settings. So it is not a test of `n_min`, although 126 is also `n_min`'s value at K = 10.
  - How the verdict floor should relate to `n_min` is still the engineer's open decision.
- **What the sweeps found.** This is what this run shows, and nothing here describes a real campaign.
  - No count run reaches a power of 0.8 in any sweep. Finding volume moves power more than the floor does. At 126 fixtures and alpha 0.025, power is 0.396 at floor 0, 0.453 at floor 1 and 0.113 at floor 0 with a volume scale of 0.25.
  - False-adopt rates sit modestly above alpha in most cells of all three sweeps, the floor-1 control included: 13 of (a)'s 16 false-adopt cells, 12 of (b)'s and 10 of (c)'s. The highest are 0.03875 at alpha 0.025 and 0.02075 at 0.0125.
  - The read-off lines' call-outs, two in (a) and one in (b), are the tail of that shift, so the grid does not single out floor 0 at 20 or 24 fixtures. Why the rates sit above alpha is undetermined.
- **The sweeps are a simulation, not a measurement.** `calibrate`'s generator settings are invented design choices, not measurements of any real campaign (`evals/review_bench/calibrate.py:48`).
- **How sparse real benchmark data is remains unmeasured,** because no real adjudicated run exists in the repository.
- **The sign-flip statistic is not wired into `analyze`.** `analyze` decides precision with the bootstrap. A later arm cannot be certified while a gate is below `n_min`. Its outcome is inconclusive, or not-certified when a test fails.
- **The committed defect list holds 44 defects on 10 distinct fixtures:** 39 on 9 in the code gate and 5 on 2 in the markdown gate. One fixture carries defects in both gates, so the gates' 9 and 2 fixtures sum to 11. Both gates fall below `n_min` and below the verdict floor today. So a later arm cannot be certified however the statistic is tuned.

The rest of this report is the record: the commands, how to read the tables, the results, and how to re-check them.

## Header lines

**Date:** 2026-12-31.
**Pin:** `d5d3ffd139ba`, the squash-merge commit of #1605, which added the generator options these sweeps use. The sweeps ran on a tree where `git diff --stat d5d3ffd139ba -- evals/review_bench/ evals/run_review_bench.py evals/run_skill_evals.py evals/measure_subagent_model_resolution.py claude/.claude/scripts/_config_dir.py` printed nothing, checked before the first invocation and after the last.
**Python:** each row of each evidence file carries its own `python_version` field. This report does not restate the value.

## What ran

The six invocations, in the order they ran. Output is the same at any worker count.

```sh
scripts/venv-run.sh python3 evals/run_review_bench.py calibrate --metric precision --k 1 --alpha 0.025 --alpha 0.0125 --replicates 4000 --finding-floor 0 --fixtures 6 --fixtures 9 --fixtures 12 --fixtures 20 --fixtures 24 --fixtures 30 --out docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-r4000.json
scripts/venv-run.sh python3 evals/run_review_bench.py calibrate --metric precision --k 1 --alpha 0.025 --alpha 0.0125 --replicates 1000 --finding-floor 0 --fixtures 60 --fixtures 126 --out docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-r1000.json
scripts/venv-run.sh python3 evals/run_review_bench.py calibrate --metric precision --k 1 --alpha 0.025 --alpha 0.0125 --replicates 4000 --fixtures 6 --fixtures 9 --fixtures 12 --fixtures 20 --fixtures 24 --fixtures 30 --out docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor1-r4000.json
scripts/venv-run.sh python3 evals/run_review_bench.py calibrate --metric precision --k 1 --alpha 0.025 --alpha 0.0125 --replicates 1000 --fixtures 60 --fixtures 126 --out docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor1-r1000.json
scripts/venv-run.sh python3 evals/run_review_bench.py calibrate --metric precision --k 1 --alpha 0.025 --alpha 0.0125 --replicates 4000 --finding-floor 0 --finding-volume-scale 0.25 --fixtures 6 --fixtures 9 --fixtures 12 --fixtures 20 --fixtures 30 --fixtures 40 --out docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-scale0.25-r4000.json
scripts/venv-run.sh python3 evals/run_review_bench.py calibrate --metric precision --k 1 --alpha 0.025 --alpha 0.0125 --replicates 1000 --finding-floor 0 --finding-volume-scale 0.25 --fixtures 60 --fixtures 126 --out docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-scale0.25-r1000.json
```

A sweep's two commands differ only in `--replicates`, the fixture counts and `--out`. The split changes no draw, because each fixture count's draws depend on that count and the seed, not on which invocation ran it.

The defaults each row records are harm normal, an over-cap share of 1.0, a delta of 0.05, 100,000 flips and seed 0. The control's floor stays at its default of 1.

The table below gives each rate's standard error, sqrt(p(1 - p)/n), at the rates that matter here, and the call-out bound at each alpha: alpha plus four standard errors. The call-out bounds, like the read-off lines' flag thresholds, come from unrounded standard errors.

| statistic | 4,000 replicates | 1,000 replicates |
|---|---|---|
| standard error at p = 0.025 | 0.0025 | 0.0049 |
| standard error at p = 0.0125 | 0.0018 | 0.0035 |
| standard error at p = 0.5 | 0.0079 | 0.0158 |
| standard error at p = 0.8 | 0.0063 | 0.0126 |
| call-out bound at alpha 0.025 (alpha plus four standard errors) | 0.0349 | 0.0447 |
| call-out bound at alpha 0.0125 (alpha plus four standard errors) | 0.0195 | 0.0266 |

## How to read the tables

- A rate counts adopting replicates over all of its row's replicates, undefined ones included (`evals/review_bench/calibrate.py:543`).
- A row's fixture count is the cell's, not its kept count. A floor-0 fixture with no finding in either arm is dropped before the test, so the test keeps fewer fixtures than the cell holds. The mean kept count and the below-20 column give the kept side.
- Each share column's label states its numerator and denominator in words.
- Below 6 kept fixtures no replicate can adopt at 0.025, and below 7 none can at 0.0125. A 6-fixture cell is therefore a structural zero at 0.0125.
- `sign_flip_path` reads `exact`, `monte-carlo` or `mixed` (`evals/review_bench/calibrate.py:545-546`).
- The regime each floor-0 sweep reaches is set by the generator's one-arm-only and neither shares.
  - At the default volume, about 14% of fixtures carry findings in only one arm and about 4% in neither, which puts about 15% of the kept fixtures at one-arm-only.
  - At a quarter of the volume, about 39% carry findings in only one arm and about 25% in neither, which puts about 52% of the kept fixtures at one-arm-only.

  The shares are worked out in rows 9 and 24 of `.claude/plans/sparse-findings-sweep.md`.
- Floor 1 adds one finding per arm per fixture (`evals/review_bench/calibrate.py:379-380`), so the control is not a pure control for sparsity. It differs from (a) in finding volume as well as in kept fixtures.
- **What k = 1 stands for.** A row shows the rule at its fixture count in this sparse regime. A 126-fixture row matches `n_min`'s value at K = 10. It does not model a K = 10 campaign. The model gives such a campaign about 40 findings per arm per fixture, against about 4 at k = 1.
- **How rows in different sweeps relate:**
  - Rows at a shared fixture count draw the same fixture latents, rates and shift.
  - In each replicate, (a) and (b) also share each fixture's draws until the first binomial draw that consumes a different number of random values. (c) shares almost none of those draws.
  - So a difference between (a) and (b) may be less noisy than sqrt(2) times one row's standard error. A difference between (c) and either may be near sqrt(2) times one row's at similar rates. No run checked either claim.
  - (a) and (b) share all eight counts. (c) shares 6, 9, 12, 20, 30, 60 and 126 with each of them. Only (a) and (b) ran 24, and only (c) ran 40.
- For a floor-0 row with sign-flip rate r and below-20 share s < 1, the rate among its replicates that keep at least 20 fixtures lies in [max(0, r - s)/(1 - s), min(r, 1 - s)/(1 - s)].
  - Here s is the below-20 column, which counts undefined replicates.
  - The bound is on this run's observed rate. It ignores the sampling error of a subset of (1 - s) times the row's replicates.
- The report calls out a false-adopt rate only when it exceeds alpha by more than four standard errors at alpha and its row's replicate count, the bound the `calibrate` tests use (`evals/test_review_bench_calibrate.py:25`).

## Results

Six tables, one per sweep and cell kind, each holding both of the sweep's files' rows in fixture-count order. The control's tables drop the mean kept count and the three below-threshold shares, because every floor-1 replicate keeps every fixture. The t-interval rates stay in the evidence, and this report does not discuss them.

### Sweep (a), floor 0, default scale: false-adopt cells (true difference -0.05)
| fixtures | replicates | sign_flip_path | sign-flip adopt rate at alpha 0.025 | sign-flip adopt rate at alpha 0.0125 | undefined share (undefined replicates over replicates) | mean kept count among defined replicates | share below 6 (undefined plus kept under 6, over replicates) | share below 7 (undefined plus kept under 7, over replicates) | share below 20 (undefined plus kept under 20, over replicates) |
|---|---|---|---|---|---|---|---|---|---|
| 6 | 4000 | exact | 0.017 | 0.0 | 0.0 | 5.8 | 0.214 | 1.0 | 1.0 |
| 9 | 4000 | exact | 0.03375 | 0.0155 | 0.0 | 8.6 | 0.0 | 0.00475 | 1.0 |
| 12 | 4000 | exact | 0.03275 | 0.01925 | 0.0 | 11.5 | 0.0 | 0.0 | 1.0 |
| 20 | 4000 | exact | 0.03875 | 0.018 | 0.0 | 19.2 | 0.0 | 0.0 | 0.5525 |
| 24 | 4000 | mixed | 0.0335 | 0.02075 | 0.0 | 23.0 | 0.0 | 0.0 | 0.003 |
| 30 | 4000 | monte-carlo | 0.02525 | 0.012 | 0.0 | 28.8 | 0.0 | 0.0 | 0.0 |
| 60 | 1000 | monte-carlo | 0.03 | 0.016 | 0.0 | 57.7 | 0.0 | 0.0 | 0.0 |
| 126 | 1000 | monte-carlo | 0.032 | 0.02 | 0.0 | 121.0 | 0.0 | 0.0 | 0.0 |

### Sweep (a), floor 0, default scale: power cells (true difference 0.0)
| fixtures | replicates | sign_flip_path | sign-flip adopt rate at alpha 0.025 | sign-flip adopt rate at alpha 0.0125 | undefined share (undefined replicates over replicates) | mean kept count among defined replicates | share below 6 (undefined plus kept under 6, over replicates) | share below 7 (undefined plus kept under 7, over replicates) | share below 20 (undefined plus kept under 20, over replicates) |
|---|---|---|---|---|---|---|---|---|---|
| 6 | 4000 | exact | 0.036 | 0.0 | 0.0 | 5.8 | 0.213 | 1.0 | 1.0 |
| 9 | 4000 | exact | 0.06925 | 0.04025 | 0.0 | 8.6 | 0.00025 | 0.00475 | 1.0 |
| 12 | 4000 | exact | 0.076 | 0.0425 | 0.0 | 11.5 | 0.0 | 0.0 | 1.0 |
| 20 | 4000 | exact | 0.09775 | 0.05475 | 0.0 | 19.2 | 0.0 | 0.0 | 0.57125 |
| 24 | 4000 | mixed | 0.11225 | 0.0715 | 0.0 | 23.0 | 0.0 | 0.0 | 0.0025 |
| 30 | 4000 | monte-carlo | 0.12075 | 0.07375 | 0.0 | 28.8 | 0.0 | 0.0 | 0.0 |
| 60 | 1000 | monte-carlo | 0.2 | 0.132 | 0.0 | 57.7 | 0.0 | 0.0 | 0.0 |
| 126 | 1000 | monte-carlo | 0.396 | 0.307 | 0.0 | 120.9 | 0.0 | 0.0 | 0.0 |

### Sweep (b), floor 1 control: false-adopt cells (true difference -0.05)
| fixtures | replicates | sign_flip_path | sign-flip adopt rate at alpha 0.025 | sign-flip adopt rate at alpha 0.0125 |
|---|---|---|---|---|
| 6 | 4000 | exact | 0.0245 | 0.0 |
| 9 | 4000 | exact | 0.03175 | 0.01575 |
| 12 | 4000 | exact | 0.0305 | 0.01975 |
| 20 | 4000 | exact | 0.02725 | 0.014 |
| 24 | 4000 | monte-carlo | 0.02875 | 0.014 |
| 30 | 4000 | monte-carlo | 0.02725 | 0.01475 |
| 60 | 1000 | monte-carlo | 0.018 | 0.009 |
| 126 | 1000 | monte-carlo | 0.031 | 0.013 |

### Sweep (b), floor 1 control: power cells (true difference 0.0)
| fixtures | replicates | sign_flip_path | sign-flip adopt rate at alpha 0.025 | sign-flip adopt rate at alpha 0.0125 |
|---|---|---|---|---|
| 6 | 4000 | exact | 0.045 | 0.0 |
| 9 | 4000 | exact | 0.073 | 0.04175 |
| 12 | 4000 | exact | 0.09025 | 0.058 |
| 20 | 4000 | exact | 0.10675 | 0.06825 |
| 24 | 4000 | monte-carlo | 0.12975 | 0.0795 |
| 30 | 4000 | monte-carlo | 0.15075 | 0.09675 |
| 60 | 1000 | monte-carlo | 0.238 | 0.171 |
| 126 | 1000 | monte-carlo | 0.453 | 0.346 |

### Sweep (c), floor 0, scale 0.25: false-adopt cells (true difference -0.05)
| fixtures | replicates | sign_flip_path | sign-flip adopt rate at alpha 0.025 | sign-flip adopt rate at alpha 0.0125 | undefined share (undefined replicates over replicates) | mean kept count among defined replicates | share below 6 (undefined plus kept under 6, over replicates) | share below 7 (undefined plus kept under 7, over replicates) | share below 20 (undefined plus kept under 20, over replicates) |
|---|---|---|---|---|---|---|---|---|---|
| 6 | 4000 | exact | 0.00725 | 0.0 | 0.018 | 4.6 | 0.813 | 1.0 | 1.0 |
| 9 | 4000 | exact | 0.0265 | 0.00875 | 0.001 | 6.7 | 0.169 | 0.402 | 1.0 |
| 12 | 4000 | exact | 0.03425 | 0.0185 | 0.0 | 9.0 | 0.01075 | 0.04775 | 1.0 |
| 20 | 4000 | exact | 0.03325 | 0.0165 | 0.0 | 15.0 | 0.0 | 0.0 | 0.997 |
| 30 | 4000 | mixed | 0.025 | 0.01425 | 0.0 | 22.5 | 0.0 | 0.0 | 0.11825 |
| 40 | 4000 | mixed | 0.0275 | 0.01475 | 0.0 | 30.0 | 0.0 | 0.0 | 0.0 |
| 60 | 1000 | monte-carlo | 0.033 | 0.015 | 0.0 | 45.1 | 0.0 | 0.0 | 0.0 |
| 126 | 1000 | monte-carlo | 0.022 | 0.011 | 0.0 | 94.4 | 0.0 | 0.0 | 0.0 |

### Sweep (c), floor 0, scale 0.25: power cells (true difference 0.0)
| fixtures | replicates | sign_flip_path | sign-flip adopt rate at alpha 0.025 | sign-flip adopt rate at alpha 0.0125 | undefined share (undefined replicates over replicates) | mean kept count among defined replicates | share below 6 (undefined plus kept under 6, over replicates) | share below 7 (undefined plus kept under 7, over replicates) | share below 20 (undefined plus kept under 20, over replicates) |
|---|---|---|---|---|---|---|---|---|---|
| 6 | 4000 | exact | 0.00825 | 0.0 | 0.01775 | 4.5 | 0.8345 | 1.0 | 1.0 |
| 9 | 4000 | exact | 0.04425 | 0.0165 | 0.0025 | 6.7 | 0.1665 | 0.40525 | 1.0 |
| 12 | 4000 | exact | 0.047 | 0.02625 | 0.00025 | 9.0 | 0.0125 | 0.0525 | 1.0 |
| 20 | 4000 | exact | 0.0595 | 0.034 | 0.0 | 15.0 | 0.0 | 0.0 | 0.99825 |
| 30 | 4000 | mixed | 0.07225 | 0.04025 | 0.0 | 22.5 | 0.0 | 0.0 | 0.109 |
| 40 | 4000 | monte-carlo | 0.07025 | 0.04125 | 0.0 | 30.0 | 0.0 | 0.0 | 0.0 |
| 60 | 1000 | monte-carlo | 0.076 | 0.037 | 0.0 | 45.1 | 0.0 | 0.0 | 0.0 |
| 126 | 1000 | monte-carlo | 0.113 | 0.075 | 0.0 | 94.4 | 0.0 | 0.0 | 0.0 |

The read-off lines, one per sweep and alpha for each kind of cell. A power line names the smallest count run whose rate reaches 0.8, the power `n_min` is built for (`evals/review_bench/analysis.py:75`), or says none does, and flags any rate within two standard errors of 0.8. A false-adopt line lists every rate past the call-out bound, or says none is.

- False-adopt, sweep (a), alpha 0.025: rates past the call-out bound: 20 fixtures (rate 0.03875, bound 0.0349).
- False-adopt, sweep (a), alpha 0.0125: rates past the call-out bound: 24 fixtures (rate 0.02075, bound 0.0195).
- False-adopt, sweep (b), alpha 0.025: no rate is past its call-out bound.
- False-adopt, sweep (b), alpha 0.0125: rates past the call-out bound: 12 fixtures (rate 0.01975, bound 0.0195).
- False-adopt, sweep (c), alpha 0.025: no rate is past its call-out bound.
- False-adopt, sweep (c), alpha 0.0125: no rate is past its call-out bound.
- Power, sweep (a), alpha 0.025: none of the counts run reaches 0.8. The highest rate is 0.396 at 126 fixtures. Rates within two standard errors of 0.8 (within 0.0126 at 4,000 replicates, 0.0253 at 1,000 replicates): none.
- Power, sweep (a), alpha 0.0125: none of the counts run reaches 0.8. The highest rate is 0.307 at 126 fixtures. Rates within two standard errors of 0.8 (within 0.0126 at 4,000 replicates, 0.0253 at 1,000 replicates): none.
- Power, sweep (b), alpha 0.025: none of the counts run reaches 0.8. The highest rate is 0.453 at 126 fixtures. Rates within two standard errors of 0.8 (within 0.0126 at 4,000 replicates, 0.0253 at 1,000 replicates): none.
- Power, sweep (b), alpha 0.0125: none of the counts run reaches 0.8. The highest rate is 0.346 at 126 fixtures. Rates within two standard errors of 0.8 (within 0.0126 at 4,000 replicates, 0.0253 at 1,000 replicates): none.
- Power, sweep (c), alpha 0.025: none of the counts run reaches 0.8. The highest rate is 0.113 at 126 fixtures. Rates within two standard errors of 0.8 (within 0.0126 at 4,000 replicates, 0.0253 at 1,000 replicates): none.
- Power, sweep (c), alpha 0.0125: none of the counts run reaches 0.8. The highest rate is 0.075 at 126 fixtures. Rates within two standard errors of 0.8 (within 0.0126 at 4,000 replicates, 0.0253 at 1,000 replicates): none.

## `n_min` and the verdict floor

`n_min` is how many fixtures each gate needs before `analyze` can certify a later arm. It is the count that gives 80% power to rule out a 5-point drop at one-sided alpha 0.025, under a planning variance fixed at design time (`evals/review_bench/analysis.py:56-77`). It counts every distinct fixture in a gate's precision set, whether or not the fixture carries a finding.

`n_min` is 974 at K = 1, the k these sweeps ran, and 126 at K = 10, the harness default.

`calibrate`'s generator draws its rates and volumes from its own invented settings, not from the planning variance. So no row estimates power at `n_min`. A row that reaches 0.8 below 974 or 126 does not show that `n_min` is conservative.

The verdict floor is a bar of 20 kept fixtures with findings, recorded in row 13 of `.claude/plans/sparse-findings-sweep.md`. No code reads it yet. It counts only the fixtures the sign-flip test keeps, the ones with a finding in at least one compared arm.

The two bars count different things, so neither implies the other. The 20- and 126-fixture rows and the below-20 column are the sweep figures that bear on them.

How the floor should relate to `n_min` is an open decision for the engineer. This report names the question and recommends nothing.

## Limits

Only k = 1, normal harm, an over-cap share of 1.0 and seed 0 ran. The 60- and 126-fixture cells ran 1,000 replicates, and the rest ran 4,000. Rates are not split by kept count.

## Recipes

The defect recount runs against the pinned commit and prints three lines:

```sh
git show d5d3ffd139ba:evals/review_bench/defects.json | jq -r 'def gate: if .file_is_markdown then (if .source == "szz" then "secondary" else "markdown" end) elif .source == "pr-comment" then "secondary" else "code" end; [.[] | select(gate != "secondary") | {gate: gate, fixture: (.base_commit + ".." + .head_commit)}] | (group_by(.gate)[] | "\(.[0].gate): \(length) defects on \(map(.fixture) | unique | length) fixtures"), "both gates: \(length) defects on \(map(.fixture) | unique | length) fixtures"'
```

Expected output:

```text
code: 39 defects on 9 fixtures
markdown: 5 defects on 2 fixtures
both gates: 44 defects on 10 fixtures
```

Its gate mapping mirrors `GATING_RULE` (`evals/review_bench/analysis.py:226-233`) but counts an unknown source as code where `gate_of` refuses it.

Two `jq` recipes, each of which runs on any evidence file. The first prints each row's sign-flip rates:

```sh
jq -r '.[] | "fixtures=\(.fixtures) true_difference=\(.true_difference) replicates=\(.replicates) " + ([.alphas[] | "alpha=\(.alpha) sign_flip_adopt_rate=\(.sign_flip_adopt_rate)"] | join(" "))' docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-r4000.json
```

The second prints each floor-0 row's undefined share, mean kept count among defined replicates, and shares below 6, 7 and 20 kept fixtures by the rate-explaining rule:

```sh
jq -r '.[] | select(has("replicates_by_kept_fixtures")) | . as $row | ($row.replicates_by_kept_fixtures | to_entries | map({kept: (.key | tonumber), count: .value})) as $histogram | ($row.replicates - $row.undefined_replicates) as $defined | "fixtures=\($row.fixtures) true_difference=\($row.true_difference) undefined_share=\($row.undefined_replicates / $row.replicates) mean_kept=\(if $defined > 0 then ($histogram | map(.kept * .count) | add) / $defined else null end) " + ([6, 7, 20] | map(. as $threshold | "below_\($threshold)_share=\(($row.undefined_replicates + ($histogram | map(select(.kept < $threshold) | .count) | add // 0)) / $row.replicates)") | join(" "))' docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-r4000.json
```

## Evidence

Six files under `evidence/`, each the `--out` file of one invocation in "What ran", committed as written:

- `floor0-r4000.json` and `floor0-r1000.json`: sweep (a), the first and second invocations.
- `floor1-r4000.json` and `floor1-r1000.json`: sweep (b), the third and fourth.
- `floor0-scale0.25-r4000.json` and `floor0-scale0.25-r1000.json`: sweep (c), the fifth and sixth.

Each `-r4000` file holds 12 rows and each `-r1000` file 4, one per fixture count and true difference.

What the fields in a row mean (`summarize_cell`, `evals/review_bench/calibrate.py:540-583`):

- `k`: how many times each arm runs on each defect. In `calibrate`'s precision draws, it scales how many findings a fixture is expected to get. See "What k = 1 stands for" under "How to read the tables".
- `replicates`: how many simulated campaigns the row's rates are taken over.
- `true_difference` and `delta`: `true_difference` is the new arm's true precision minus the baseline's. A row at -0.05 is a false-adopt cell, and a row at 0.0 is a power cell. `delta` is the margin, so a false-adopt row sits at minus `delta`.
- `acted_fixtures` and `over_cap_share`: how many fixtures, and what share of them, can have a new-arm rate that differs from the baseline's. The share is 1.0 in every row, so `acted_fixtures` equals `fixtures`.
- `harm`: how the true difference is spread over the fixtures `acted_fixtures` counts. `normal`, the only value run, gives each of them the same shift, plus noise of its own.
- `flips` and `sign_flip_path`: an `exact` replicate works out its p-value from every sign pattern of its kept fixtures and does not use `flips`. A `monte-carlo` replicate keeps too many fixtures for that, so it draws `flips` random sign patterns instead. A `mixed` row holds replicates of both kinds.
- `alphas`: one entry per one-sided alpha. `sign_flip_adopt_rate` is the rate the report's tables give. `t_interval_adopt_rate` is the same kind of rate for the fixture t-interval, which this report does not discuss.
- `finding_floor` and `finding_volume_scale`: the floor and volume scale that set the sweeps apart in "In plain terms". A row omits each one at its default, 1 and 1.0. So sweep (b)'s rows carry neither, and sweep (a)'s carry only the floor.
- `undefined_replicates`: how many replicates could not compute the statistic (`precision_fixture_terms` in `evals/review_bench/analysis.py`). This happens when fewer than two fixtures carry a finding, or when one arm carries none at all. These replicates adopt nothing.
- `replicates_by_kept_fixtures`: each key is a kept-fixture count, and each value is how many defined replicates kept that many. Only floor-0 rows carry it. Its values plus `undefined_replicates` add up to `replicates`.
- `cells_planned`: how many cells the row's invocation planned. It equals the row count of the row's file.
- The other fields are covered elsewhere: `metric` in "In plain terms", `seed` in "What ran", `fixtures` in "How to read the tables" and `python_version` in "Header lines".
