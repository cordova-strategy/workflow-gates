# Sparse-findings sweep report: run the calibrate sweeps and record the rates

## Context

Goal: run `calibrate`'s precision sweeps in the sparse-findings regime and record the simulated false-adopt and power rates in a dated report under `docs/reports/`, so the engineer can see how many fixtures with findings the sign-flip rule needs before deciding how many defects to curate.

Ask: "Report in follow-up (Recommended)", the label the engineer selected when asked whether the `docs/reports/` report moves out of PR 3 to a follow-up pinned to its squash-merge commit (recorded in `.claude/plans/sparse-findings-sweep.md`, Context). Later, on the follow-up's value: "you should definitely do the sweeps". On planning it: "Yeah, go ahead on the planet basis" (as transcribed), after the session proposed adding a 9-fixture cell, optional larger cells near N_min, and report wording on the verdict floor.

Why now: PR 3 merged (#1605), so `calibrate` can draw fixtures with findings in one arm or neither (`--finding-floor 0`) and scale finding volume (`--finding-volume-scale`). Until the sweeps run, the false-adopt and power rates of the precision sign-flip rule in that regime are unmeasured, even in simulation.

What the sweeps are and are not:
- They are simulations. `calibrate` draws finding counts from a random model whose settings are invented, not measured from any real campaign (`evals/review_bench/calibrate.py`, module docstring). A sparse regime it reaches is one the model produces, not one anyone has observed.
- They do not measure how sparse real benchmark data is. No real adjudicated run exists in the repository.
- They measure the sign-flip statistic from `evals/review_bench/analysis.py`, which `analyze` does not call yet. `analyze` still decides precision with the bootstrap and marks a gate short below `n_min` fixtures (126 at K = 10).
- The committed defect list holds 44 defects on 10 distinct fixtures: 39 on 9 fixtures in the code gate and 5 on 2 in the markdown gate (`evals/review_bench/defects.json`). Both gates are short against `n_min` today, so a later arm cannot be certified however the statistic is tuned. Its outcome is "inconclusive", or "not-certified" when a test fails (`evals/review_bench/analysis.py:767-780`).

Intended outcome, this PR delivers:
- the sweeps' `--out` files and one dated report that states their rates and what they do and do not show;
- the report's reading of how the engineer's chosen verdict floor of 20 kept fixtures relates to `n_min`, stated as an open decision for the engineer, not as a decision.

Out of scope for this PR: wiring the statistic, the floor or any constant into `analyze`; growing the defect list; any real benchmark run, judge run or other model spend.

## Approach

Run three `calibrate` precision sweeps at k = 1 and commit their `--out` files unedited as the report's evidence. Each sweep runs as two invocations, because `--replicates` takes one value per invocation (row 29). Then write one dated report under `docs/reports/` whose computed figures an uncommitted check script renders from those files and finds as whole lines in the report. The report pins PR 3's squash-merge commit `d5d3ffd139ba` and states what a simulation can and cannot show. It explains `n_min` and the verdict floor in plain language and does not decide how they relate. No sweep starts until the engineer has cleared the machine and says to go ahead (row 28).

The three sweeps share every setting except the finding floor, the volume scale and the fixture counts:
- (a) floor 0 at the default scale, at 6, 9, 12, 20, 24, 30, 60 and 126 fixtures;
- (b) floor 1 as the control, at the same eight counts as (a);
- (c) floor 0 at a volume scale of 0.25, at 6, 9, 12, 20, 30, 40, 60 and 126 fixtures.

Each sweep runs 4,000 replicates per cell at 40 fixtures or fewer and 1,000 at 60 and 126 (rows 8 and 28). Row 16 states which draws rows at a shared fixture count share, and how that bears on the noise in a difference between sweeps.

Alternatives set aside:
- **Pin the commit the sweeps ran at.** A branch commit drops out of `main` at the squash merge (G1). A later `main` commit departs from the pin the engineer's selected label answered (row 1). M1's identity check makes `d5d3ffd139ba` exact for every in-tree function the figures pass through (row 6).
- **Run the sweeps from a separate worktree checked out at the pin.** It proves the same byte-identity as M1's diff, at the cost of a second worktree and a venv path from it.
- **One replicate count for every cell.** 4,000 everywhere is the earlier plan's design. staff-sdet's probe put it at about 20 to 25 CPU-hours (row 20). Scaled by replicates and kept count, most of that falls in the 60- and 126-fixture cells. 1,000 everywhere widens a 2.5% rate's standard error to about 0.0049 at the counts nearest the verdict floor of 20 (row 8).
- **Lower `--flips` on the Monte Carlo cells to save time.** The cells would then calibrate a coarser p-value than the production `SIGN_FLIP_RESAMPLES` (`evals/review_bench/analysis.py:48`).
- **Keep the control at the dispatching session's proposed counts.** (a)'s 60- and 126-fixture rows would then have no floor-1 pair, which leaves the floor's effect unread at the counts nearest `n_min`.
- **A floor-1 control at scale 0.25, other k values, concentrated harm, or an over-cap share below 1.** None bears on the question the Context asks, and each adds a sweep (Out of scope).
- **A 2-fixture cell for the markdown gate.** Below 6 kept fixtures no replicate can adopt at either alpha (row 15), so the cell's rates are known without running it.
- **Hand-copied tables.** About two hundred figures would go in with no mechanical check.
- **A jq-only check.** M4's two jq recipes print every table figure. The whole-line presence check and the command comparison need string matching and parsing that a short Python script does plainly.
- **Invariants on the evidence rows, each with a seeded violation.** They would re-verify `calibrate`, which this PR does not change, rather than the report's agreement with its evidence.
- **Commit the check script.** It is code, and this PR adds only the report, its evidence and one README row (Out of scope). Without it, a reader can recompute every table figure from the evidence with M4's two jq recipes and the defect recount. A reader cannot rerun the whole-line presence check or the command comparison. So a slip between a recipe's output and the report is left for the reader to spot by eye.
- **One background job per sweep, chaining its two invocations.** The repository's `claude/.claude/CLAUDE.md` routes a multi-step Bash recipe to a script. With one invocation per job, each completion notice is the cue to count one `--out` file (row 30).
- **Poll each `--out` file for a stalled row count instead of bounding each job with `timeout`.** Nothing wakes the session to poll. A job that `timeout` stops ends and reports like any finished job (row 30).
- **Signal a PID recorded at launch, or stop the job through the harness.** Recording `timeout`'s PID needs a wrapper around M2's command. A harness stop misses `timeout` and its child if it signals the job's shell or its group, and row 30 leaves unverified how it signals a job.
- **Source the hook's detector constants into step 5's scan.** A scratch script sourcing `claude/.claude/hooks/_lib.sh` would share the hook's definitions exactly. That library's top-level side effects are unread here, and step 5's broader patterns already match every string the hook's detectors match (row 32).
- **More redaction scans: a session-run blocklist scan, enumerate-for-confirmation scans, seeded-positive controls and a re-run on staged content** (row 34). The figures are synthetic and each evidence row's keys are fixed (rows 9 and 13). The only free text is the report's prose, which the session writes and step 5's by-hand read covers. The hook already runs the blocklist tier at commit and PR creation when the private-projects blocklist file is populated (row 35).
- **Hide the new `evidence/` from Grep in `.rgignore`**, as the 2026-11-19 study's entry does (`.rgignore:6-8`). That study's evidence is a verbatim copy of reviewed prose. This one holds `calibrate`'s JSON rows only, so it misleads no search (Out of scope).

### Assumption ledger

**Root:** The precision sign-flip rule's false-adopt and power rates in the sparse-findings regime are unmeasured, even in simulation (`.claude/plans/sparse-findings-sweep.md` row 20). PR 3 added the generator options that reach that regime, but nothing has run them. So the engineer cannot yet see how many fixtures with findings the rule needs before choosing how many defects to curate (Context).

**Givens:**
- G1. The repository allows only squash merges, so no commit on this branch becomes an ancestor of `main`. Reason: a repository setting the owner controls, outside this plan. `.claude/plans/sparse-findings-sweep.md` row 17 records the `gh repo view` output.
- G2. The repository is public. Every artifact, this plan and the PR body included, falls under the repository `CLAUDE.md`'s "Redact private-project-identifying content". Reason: that rule and its hook lie outside this plan.
- G3. On m values the exact sign-flip test's smallest p-value is 1/2^m, and the Monte Carlo path's is 1/(flips + 1) (`evals/review_bench/analysis.py:506-516`). Reason: the methods impose it.

**Mechanisms:**
- **M1. The pin and its identity check.** The check is `git diff --stat d5d3ffd139ba -- evals/review_bench/ evals/run_review_bench.py evals/run_skill_evals.py evals/measure_subagent_model_resolution.py claude/.claude/scripts/_config_dir.py`. It passes when it prints nothing, and any listed path fails it (row 33). Given one commit, `git diff` compares it with the working tree, so the check also catches an uncommitted edit.
  - The first check runs after the engineer's go-ahead, immediately before the first invocation. It runs again after any go-ahead that follows a pause. On a failure, stop and report without running a sweep.
  - The second runs after the last sweep, before M3 starts. On a failure, stop and report, and commit no evidence.
  - Nothing merges `main` or edits those paths between the two checks.
  - The report's header pins `d5d3ffd139ba` as PR 3's squash-merge commit (#1605). It states that the sweeps ran on a tree where that command prints nothing, and it names no branch commit.
  - The plan, the report, the commit message, the PR body and every PR reply cite the commit by its 12-character prefix only (row 11). The hook never scans `gh pr comment` or `gh pr review` (`docs/private-project-redaction.md:634`), so a reply is checked by hand.

  anchors: root, row1, row5, row6, row11, row28, row33
- **M2. The six invocations**, two per sweep, run from the worktree root in this order:

```sh
scripts/venv-run.sh python3 evals/run_review_bench.py calibrate --metric precision --k 1 --alpha 0.025 --alpha 0.0125 --replicates 4000 --finding-floor 0 --fixtures 6 --fixtures 9 --fixtures 12 --fixtures 20 --fixtures 24 --fixtures 30 --out docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-r4000.json
scripts/venv-run.sh python3 evals/run_review_bench.py calibrate --metric precision --k 1 --alpha 0.025 --alpha 0.0125 --replicates 1000 --finding-floor 0 --fixtures 60 --fixtures 126 --out docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-r1000.json
scripts/venv-run.sh python3 evals/run_review_bench.py calibrate --metric precision --k 1 --alpha 0.025 --alpha 0.0125 --replicates 4000 --fixtures 6 --fixtures 9 --fixtures 12 --fixtures 20 --fixtures 24 --fixtures 30 --out docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor1-r4000.json
scripts/venv-run.sh python3 evals/run_review_bench.py calibrate --metric precision --k 1 --alpha 0.025 --alpha 0.0125 --replicates 1000 --fixtures 60 --fixtures 126 --out docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor1-r1000.json
scripts/venv-run.sh python3 evals/run_review_bench.py calibrate --metric precision --k 1 --alpha 0.025 --alpha 0.0125 --replicates 4000 --finding-floor 0 --finding-volume-scale 0.25 --fixtures 6 --fixtures 9 --fixtures 12 --fixtures 20 --fixtures 30 --fixtures 40 --out docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-scale0.25-r4000.json
scripts/venv-run.sh python3 evals/run_review_bench.py calibrate --metric precision --k 1 --alpha 0.025 --alpha 0.0125 --replicates 1000 --finding-floor 0 --finding-volume-scale 0.25 --fixtures 60 --fixtures 126 --out docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-scale0.25-r1000.json
```

  - When asking for the engineer's go-ahead (row 28), the session restates the current footprint: about 9 to 10 CPU-hours, several wall-hours at `--workers 4` (row 20).
  - `mkdir -p evals/review_bench/.local/sparse-findings-sweep` runs first. The shell opens a redirect's target before the command starts, and that gitignored directory (`.gitignore:48`) does not exist yet. `--out` needs no such step, because `atomic_write_text` creates its parent (`evals/review_bench/defects.py:225`).
  - Each invocation runs as a background Bash job, one at a time (row 30). Its command line is the one above with `nice timeout -k 1m 6h` in front and `--workers 4` added. `nice` yields the CPU to other processes in the same login session's cgroup. Its stdout and stderr go to `<name>.stdout` and `<name>.stderr` in the scratch directory, where `<name>` is the `--out` file's base name without `.json`.
  - An invocation is complete when `jq length` on its `--out` file, run after the job's completion notice, prints 12 for an `-r4000` file or 4 for an `-r1000` file. The job's exit status is not part of the test (row 33). The next invocation starts only then, and a complete one never reruns.
  - Harm (normal), over-cap share (1.0), delta, flips and seed (0) stay at their defaults, and the control's floor stays at its default of 1. Each row records every one of them.
  - Output is the same at every worker count (`evals/review_bench/calibrate.py:543-544`). Stdout repeats the `--out` rows, and stderr carries timings (row 9), so neither is committed.
  - The `--out` files are committed as written. No step edits, reformats or regenerates them.
  - The 6h bound is about three times the costliest invocation's pessimistic estimate (row 20). `-k 1m` kills a job still running a minute past the bound (row 30).
  - If `jq length` prints any other count or `jq` errors, `timeout`'s expiry included, stop and report to the engineer with the tail of the job's `.stderr`. Do not rerun with a lower `--replicates` or `--flips`, and commit no partial `--out` file. A nonzero exit shown on a complete invocation is reported.
  - To pause at the engineer's request while the job runs, the session runs `pgrep -f '^timeout .*run_review_bench.py calibrate.*<name>'`. It sends SIGTERM to the printed PID only when exactly one prints, and otherwise reports the output to the engineer and signals nothing (row 30).
    - The job's completion notice is the cue to tell the engineer the machine is free, because `timeout` signals its whole process group, workers included, and interpreter exit joins each worker (row 30).
    - After the pause, a short `jq length` count is expected and is reported as the pause, and the partial `--out` file is not committed.
    - `calibrate` has no resume, so that invocation reruns whole on the next go-ahead.

  anchors: root, row2, row3, row4, row8, row9, row16, row20, row23, row28, row29, row30, row33, row38
- **M3. The check script**, `evals/review_bench/.local/sparse-findings-sweep/check_report.py`, never committed. It takes a report path as its one argument. It reads the six evidence files from the report directory's fixed `evidence/` path, so a mutated copy of the report anywhere is checked against the real evidence. Its last output line is `PASS`, or `FAIL` followed by the checks that failed (row 33).
  - Each `-r4000` file holds 12 rows and each `-r1000` file 4 (row 29).
  - All 48 rows carry one `python_version` (row 10).
  - It parses each command in the report's "What ran" block. Each parsed command must equal its M2 line (the command comparison). Its settings must also match every row of the evidence file its `--out` names: k, both alphas, replicates, floor, scale and the fixture counts in order.
  - It renders each Results table as a block: its heading line, its column-header line with the share labels, its separator line, and its rows in fixture-count order. A row carries:
    - each rate as the evidence file's own JSON text writes it, which Python's `repr` of the loaded float reproduces;
    - the undefined share and the shares below 6, 7 and 20 kept fixtures, by the rate-explaining rule (row 25), as `repr` of the float;
    - the mean kept count among defined replicates (row 25's second rule), to one decimal.
  - It also renders:
    - M4's read-off lines;
    - the standard-error table, from row 8's formula;
    - the `n_min` line, from `analysis.n_min` (row 17);
    - the defect recount's three output lines, from Verification step 4's saved output (row 21).
  - It asserts that each rendered line appears in the report as a whole line, byte for byte (the whole-line presence check). It asserts that each rendered table appears as a contiguous block of lines (the block-contiguity check).
  - It runs each jq recipe in the report's Recipes on every evidence file the recipe applies to. Each recipe prints one line per applicable row, and each value equals the renderer's unrounded value when compared as floats.
  - It prints every numeric token on a report line it did not render, with its line number, for Verification step 3.
  - It invokes `jq` with an argument vector and fixed evidence paths, never through a shell string built from report text.

  anchors: row8, row10, row17, row21, row25, row29, row33
- **M4. The report**, `docs/reports/2026-12-31-sparse-findings-sweep/findings.md`. Its sections, in order:
  - **In plain terms.** A few sentences on what ran, then five statements:
    - What the sweeps found, stated as what this run shows (row 36):
      - No count run reaches a power of 0.8 in any sweep. Finding volume moves power more than the floor does. At 126 fixtures and alpha 0.025, power is 0.396 at floor 0, 0.453 at floor 1 and 0.113 at floor 0 with a volume scale of 0.25.
      - False-adopt rates sit modestly above alpha in most cells of all three sweeps, the floor-1 control included: 13 of (a)'s 16 false-adopt cells, 12 of (b)'s and 10 of (c)'s. The highest are 0.03875 at alpha 0.025 and 0.02075 at 0.0125.
      - The read-off lines' call-outs, two in (a) and one in (b), are the tail of that shift, so the grid does not single out floor 0 at 20 or 24 fixtures. Why the rates sit above alpha is undetermined.
    - The sweeps are a simulation, not a measurement. `calibrate`'s generator settings are invented design choices, not measurements of any real campaign (`evals/review_bench/calibrate.py:48`).
    - How sparse real benchmark data is remains unmeasured, because no real adjudicated run exists in the repository (row 7).
    - The sign-flip statistic is not wired into `analyze`. `analyze` decides precision with the bootstrap. A later arm cannot be certified while a gate is below `n_min`. Its outcome is inconclusive, or not-certified when a test fails (row 22).
    - The committed defect list holds 44 defects on 10 distinct fixtures: 39 on 9 in the code gate and 5 on 2 in the markdown gate (row 21). One fixture carries defects in both gates, so the gates' 9 and 2 fixtures sum to 11. Both gates fall below `n_min` and below the verdict floor today. So a later arm cannot be certified however the statistic is tuned.
  - **Header lines**, laid out as in the 2026-11-19 comment-docstring study:
    - Date: the run date.
    - Pin: per M1.
    - Python: a pointer to each row's `python_version` field, with no value restated (row 10).
  - **What ran.**
    - The six commands from M2, with no `timeout`, `--workers` or redirects, and one sentence saying output is the same at any worker count.
    - One sentence saying a sweep's two commands differ only in `--replicates`, the fixture counts and `--out`, and that the split changes no draw (row 29).
    - The defaults each row records.
    - The standard-error table: sqrt(p(1 - p)/n) at p = 0.025, 0.0125, 0.5 and 0.8, and the call-out bound at each alpha, for n = 4,000 and n = 1,000, to four decimals (row 8). The call-out bounds, like the read-off lines' flag thresholds, come from unrounded standard errors.
  - **How to read the tables.**
    - A rate counts adopting replicates over all of its row's replicates, undefined ones included (`calibrate.py:543`).
    - A row's fixture count is the cell's, not its kept count. The mean kept count and the below-20 column give the kept side.
    - Each share column's label states its numerator and denominator in words, by the rule `.claude/plans/sparse-findings-sweep.md` row 25 states, which the report cites.
    - Below 6 kept fixtures no replicate can adopt at 0.025, and below 7 none can at 0.0125 (row 15).
    - `sign_flip_path` reads `exact`, `monte-carlo` or `mixed` (`calibrate.py:545-546`).
    - The regime each floor-0 sweep reaches, by citing the one-arm-only shares in `.claude/plans/sparse-findings-sweep.md` rows 9 and 24.
    - Floor 1 adds one finding per arm per fixture (`calibrate.py:379-380`), so the control is not a pure control for sparsity (row 37).
    - What k = 1 stands for (row 18). A row shows the rule at its fixture count in this sparse regime. A 126-fixture row matches `n_min`'s value at K = 10. It does not model a K = 10 campaign. The model gives such a campaign about 40 findings per arm per fixture, against about 4 at k = 1.
    - How rows in different sweeps relate (row 16):
      - Rows at a shared fixture count draw the same fixture latents, rates and shift.
      - In each replicate, (a) and (b) also share each fixture's draws until the first binomial draw that consumes a different number of random values. That shared run is typically the first fixture or so. (c) shares almost none of those draws.
      - So a difference between (a) and (b) is likely less noisy than sqrt(2) times one row's standard error, by an amount not measured. The reduction is largest at small fixture counts and small near 126. A difference between (c) and either is near sqrt(2) times one row's at similar rates.
      - (a) and (b) share all eight counts. (c) shares 6, 9, 12, 20, 30, 60 and 126 with each of them. Only (a) and (b) ran 24, and only (c) ran 40.
    - For a floor-0 row with sign-flip rate r and below-20 share s < 1, the rate among its replicates that keep at least 20 fixtures lies in [max(0, r - s)/(1 - s), min(r, 1 - s)/(1 - s)].
      - Here s is the below-20 column, which counts undefined replicates (row 25).
      - The bound is on this run's observed rate. It ignores the sampling error of a subset of (1 - s) times the row's replicates.
    - The report calls out a false-adopt rate only when it exceeds alpha by more than four standard errors at alpha and its row's replicate count, the bound the `calibrate` tests use (`evals/test_review_bench_calibrate.py:25`, row 8).
  - **Results.** Six tables, one per sweep and cell kind, each holding both of the sweep's files' rows in fixture-count order. Then the read-off lines.
    - A floor-0 table's columns: fixtures, replicates, `sign_flip_path`, the sign-flip rate at 0.025 and at 0.0125, the undefined share, the mean kept count among defined replicates, and the shares below 6, 7 and 20 kept fixtures.
    - The control's tables drop the mean kept count and the three below-threshold shares, with one sentence saying every floor-1 replicate keeps every fixture (row 14).
    - For each sweep and alpha, one read-off line names the smallest of the counts run whose power cell's sign-flip rate reaches 0.8, the power `n_min` is built for (`analysis.py:75`), or says none of the counts run reaches it.
      - It gives the named row's mean kept count beside its fixture count.
      - It says the grid ran no count between the named one and the next smaller one, so the rate may first reach 0.8 anywhere in that gap.
      - It flags every power rate within two standard errors of 0.8 at its row's replicate count: within about 0.0126 at 4,000 replicates and 0.0253 at 1,000.
    - For each sweep and alpha, one read-off line lists every false-adopt rate past the call-out bound, or says none is.
    - One sentence says the t-interval rates stay in the evidence and the report does not discuss them.
  - **`n_min` and the verdict floor**, in plain language (rows 17, 19 and 22):
    - `n_min` is how many fixtures each gate needs before `analyze` can certify a later arm. It is the count that gives 80% power to rule out a 5-point drop at one-sided alpha 0.025, under a planning variance fixed at design time (`analysis.py:56-77`). It counts every distinct fixture in a gate's precision set, whether or not the fixture carries a finding.
    - One line gives its value by the campaign's K: 974 at K = 1, the k these sweeps ran, and 126 at the harness default K = 10.
    - `calibrate`'s generator draws its rates and volumes from its own invented settings, not from the planning variance. So no row estimates power at `n_min`. A row that reaches 0.8 below 974 or 126 does not show that `n_min` is conservative.
    - The verdict floor is the 20 fixtures with findings the engineer chose. No code reads it yet. It counts only the fixtures the sign-flip test keeps, the ones with a finding in at least one compared arm.
    - The two bars count different things, so neither implies the other. The 20- and 126-fixture rows and the below-20 column are the sweep figures that bear on them.
    - How the floor should relate to `n_min` is an open decision for the engineer. The report names the question and recommends nothing.
  - **Limits.** Only k = 1, normal harm, an over-cap share of 1.0 and seed 0 ran. The 60- and 126-fixture cells ran 1,000 replicates, and the rest ran 4,000. Rates are not split by kept count.
  - **Recipes.** Verification step 4's defect recount with its three output lines. A note says its gate mapping mirrors `GATING_RULE` (`analysis.py:222-229`) but counts an unknown source as code where `gate_of` refuses it. Then two jq lines, each of which runs on any evidence file. The first prints each row's sign-flip rates:

```sh
jq -r '.[] | "fixtures=\(.fixtures) true_difference=\(.true_difference) replicates=\(.replicates) " + ([.alphas[] | "alpha=\(.alpha) sign_flip_adopt_rate=\(.sign_flip_adopt_rate)"] | join(" "))' docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-r4000.json
```

  The second prints each floor-0 row's undefined share, mean kept count among defined replicates, and shares below 6, 7 and 20 kept fixtures by the rate-explaining rule:

```sh
jq -r '.[] | select(has("replicates_by_kept_fixtures")) | . as $row | ($row.replicates_by_kept_fixtures | to_entries | map({kept: (.key | tonumber), count: .value})) as $histogram | ($row.replicates - $row.undefined_replicates) as $defined | "fixtures=\($row.fixtures) true_difference=\($row.true_difference) undefined_share=\($row.undefined_replicates / $row.replicates) mean_kept=\(if $defined > 0 then ($histogram | map(.kept * .count) | add) / $defined else null end) " + ([6, 7, 20] | map(. as $threshold | "below_\($threshold)_share=\(($row.undefined_replicates + ($histogram | map(select(.kept < $threshold) | .count) | add // 0)) / $row.replicates)") | join(" "))' docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-r4000.json
```

  - **Evidence.** The six files, which sweep and invocation wrote each, and a statement that each is the `--out` file as written.

  The report carries no timing, worker count, absolute path or machine identifier, and no figure with a per-project or per-account dimension (rows 10 and 13). Each row's `python_version` is the one environment-derived field, kept so each evidence file stays byte-identical to its `--out` file. The rule of no timing, worker count, absolute path or machine identifier covers the report and its evidence only. Beyond what the report may carry, this plan may carry only interpreter and tool versions, worker counts and timings, because it records the cost basis (row 20) and the verified environment.

  anchors: root, row1, row7, row8, row10, row13, row14, row15, row16, row17, row18, row19, row21, row22, row25, row29, row36, row37, row38
- **M5. The README row.** One row goes above the two 2026-11-19 rows, newest first (row 24):

```markdown
| 2026-12-31 | [Sparse-findings sweep](2026-12-31-sparse-findings-sweep/findings.md) | Simulated false-adopt and power rates of the precision sign-flip rule in `calibrate`'s sparse-findings regime at k = 1, with the synthetic `--out` rows as evidence and the verdict floor's relation to `n_min` left open for the engineer. |
```

  anchors: row24, row38

**Rows:**
1. Moving the report to this follow-up: [engineer-verified: "Report in follow-up (Recommended)"]. Asked whether they selected it, the engineer answered "Yes, I selected it". The label answered whether the report moves out of PR 3 to a follow-up pinned to PR 3's squash-merge commit (Context). So the tag covers the move and that pin.
2. Running the sweeps in this PR: [engineer-verified: "you should definitely do the sweeps"].
3. Planning the follow-up: [engineer-verified: "Yeah, go ahead on the planet basis"], as transcribed. It answered the session's proposal of a 9-fixture cell, optional larger cells near `n_min`, and report wording on the verdict floor (Context). The quote covers going ahead on that proposal. The values that carry it out are this plan's own: 9 in every sweep, 60 and 126 in all three, and M4's wording. [unverified: the plan's design]
4. The sweep settings are the dispatching session's proposals, not the engineer's words: three sweeps at k = 1, alphas 0.025 and 0.0125, normal harm, the default over-cap share, seed 0, and the starting fixture counts from `.claude/plans/sparse-findings-sweep.md` Out of scope's first bullet. [unverified: the dispatching session's proposal] This plan keeps them and adds the control's 60 and 126 (Approach).
5. PR 3's squash-merge commit is `d5d3ffd139ba`. [verified: this session's git status lists `d5d3ffd1` as "GH-1114: sparse findings sweep (#1605)", and the dispatching session supplied the full hash]
6. Every in-tree function the figures pass through lives under `evals/review_bench/` or in `evals/run_review_bench.py`. [verified: read of `calibrate.py:31-32`, `:418-426` and `:496-502`] `runner` also imports `evals/run_skill_evals.py`, `evals/measure_subagent_model_resolution.py` and `claude/.claude/scripts/_config_dir.py` (`evals/review_bench/runner.py:42-61`). M1's diff covers all five paths, so the pin is exact for every in-tree module the figures import, whatever those three do at import. [verified: two reviewers' `git diff --stat` against the pin printed nothing for these paths, handed over] M3's `python_version` assertion covers the interpreter release.
7. No real adjudicated run exists in the repository, as the Context states. [verified: Glob of `evals/review_bench/{results,runs,campaigns}/**` returns no file]
8. Over n replicates a rate p has a standard error of sqrt(p(1 - p)/n). [verified: arithmetic]
   - At n = 4,000 it is about 0.0025 at 0.025, 0.0018 at 0.0125, 0.0063 at 0.8 and at most 0.0079, at 0.5. `run_review_bench.py:2332` states the first.
   - At n = 1,000 the same four are about 0.0049, 0.0035, 0.0126 and 0.0158.
   - Four standard errors put the call-out bound at about 0.0349 for alpha 0.025 and 0.0195 for 0.0125 at 4,000 replicates. At 1,000 they put it at about 0.0447 and 0.0266.
   - 4,000 is the CLI default (`:2333`) and the count the precision checks at `.claude/plans/decision-statistics-calibrate.md:346-348` used. The 1,000 at 60 and 126 fixtures is the session's cost proposal (row 28).
9. A row carries no timing and no worker count (`calibrate.py:543-544`), and `summarize_cell` fixes its keys (`:552-582`). Stderr carries the timings (`:298`, `:614`). [verified: read]
10. Each row's `python_version` (`calibrate.py:566`) is `platform.python_version()`, the interpreter's release number, which the draws depend on. It carries no host, OS or build data, so it is not a machine identifier. [verified: read of `calibrate.py:566`; the ciso-reviewer's reading of the function's documentation, handed over]
11. The redaction hook's long-hex detector matches any run of 32 or more hex characters in either case, and the UUID shape (`claude/.claude/hooks/_lib.sh:4985`, `docs/private-project-redaction.md:73`). So the gate is built to refuse a full 40-character commit hash in this plan, the report or the PR body, and a 12-character prefix passes it. Row 31 is why step 5 checks that shape too. The 2026-11-19 study cut its commit hash to a 12-character prefix (its `findings.md:50`). [verified: read]
12. `docs/reports/**` has no docs lint. [verified: read]
    - `_all_doc_paths` excludes it (`claude-skills/skills/tests/_skill_md_helpers.py:543-556`), and the citation-grammar corpus builds on that list (`claude-skills/skills/tests/test_skill_citation_grammar.py:478-486`).
    - `select-tests.py` still selects the hooks and skills tests for a change there (`claude/.claude/scripts/tests/test_select_tests.py:1496-1505`).
    - The only redaction check that runs on its own is `deny-private-project-refs.sh`, on the staged added lines at `git commit` and the body at `gh pr create` (`docs/private-project-redaction.md:18-22`, `deny-private-project-refs.sh:4-10`). Step 5 does not rely on it (row 31).
    - `deny-pii-in-commits.sh` is a second commit-time scan, of credential-shaped values in the staged added lines (`deny-pii-in-commits.sh:4-10`). Step 5 does not duplicate it.
13. The figures are synthetic. The repository `CLAUDE.md` puts content derived only from synthetic fixtures outside the redaction class. `docs/private-project-redaction.md` § "Publishing a tooling measurement" governs measurements of tooling in use, which these are not. [verified: read]
14. At floor 1 every replicate keeps every fixture, so the control's kept count equals its fixture count and its rows carry no histogram (`.claude/plans/sparse-findings-sweep.md` row 4, `calibrate.py:577-580`). [verified: read]
15. On the exact path the smallest kept count that can adopt is 6 at alpha 0.025 and 7 at 0.0125 (`.claude/plans/sparse-findings-sweep.md` row 11). So a 6-fixture cell is a structural zero at 0.0125 at every floor, and a 2-fixture cell is one at both alphas. [verified: arithmetic on G3]
16. Runs that differ only in the floor or the scale share each replicate's fixture latents, rates and each cell's shift at a shared fixture count. Neither setting enters the seed or the solver (`calibrate.py:283-285`, `:459-470`; `.claude/plans/sparse-findings-sweep.md` row 6, last bullet). Every fixture's latents are drawn before any count (`:321-322`). Rows at a shared count also share a replicate count and replicate indices (row 29). [verified: read]
    - A floor change leaves each Poisson mean alone and adds the floor to each binomial draw's n (`:379-385`). How many random values `random.binomialvariate` consumes can depend on n. So in each replicate, (a) and (b) share each fixture's draws until the first binomial draw that consumes a different number. [verified: read of `calibrate.py:379-385`, and staff-sdet's diff of `random.binomialvariate` on Python 3.14.10, the venv's interpreter, against 3.12, handed over] That shared run is typically the first fixture or so. [verified: staff-sdet's stdlib transcription run on 3.14.10, not the production module, handed over]
    - A scale change alters each Poisson mean. `draw_poisson` draws a mean-dependent number of exponentials (`:336-345`), so the stream shifts from the first fixture. So (c) shares almost none of (a)'s or (b)'s count draws. [verified: read, and the same transcription run]
    - So a difference between (a) and (b) is likely less noisy than sqrt(2) times one row's standard error, mostly at small fixture counts, and one involving (c) is near it. [unverified: no concordance run]
17. `analyze` applies `n_min(args.k)` (`run_review_bench.py:1761`) to the distinct fixtures of each gate's precision set (`:1584-1585`, `:1677`, `analysis.py:329-334`). [verified: read]
    - `kept_precision_defect_ids` builds that set without asking whether a fixture carries a finding (`analysis.py:189-196`).
    - `n_min(10)` is 126 (`analysis.py:73`), and the harness default K is 10 (`evals/review_bench/runner.py:94`).
    - The sign-flip test keeps only fixtures with a finding in at least one compared arm (`analysis.py:584-593`).
    - `n_min(1)` is 974. [verified: the dispatching session ran `analysis.n_min(1)` and `n_min(10)` this session, handed over; staff-sdet's hand computation agrees]
    - `calibrate` never reads the planning variance or `n_min`, so no sweep row estimates power at `n_min`. [verified: Grep of `calibrate.py` for `planning` and `n_min`]
18. `calibrate`'s precision draws use k in the expected volume (`calibrate.py:324`), the solver weight (`:228`) and the seed (`:469`), and nowhere else. The volume enters as the product of k and the scale (`.claude/plans/sparse-findings-sweep.md` row 9, last bullet). At K = 10 the model's mean volume is about 40 findings per arm per fixture, from a mean of 4 per unit of k (`:54`). [verified: read of `plan_fixtures`, `solve_shift`, `replicate_seed` and `draw_precision_counts`]
19. The verdict floor is 20 kept fixtures. The engineer selected it, as `.claude/plans/sparse-findings-sweep.md` row 13 records. No code reads it. [verified: read of that row] The dispatching session relays that the engineer does not know what the floor's relation to `n_min` means. [unverified: the dispatching session's relay, not the engineer's words] So the report explains each bar and leaves the relation open, per the Context's second intended outcome.
20. The sweeps' cost comes from the default 100,000 flips (`analysis.py:48`), which run on every replicate that keeps more than 20 fixtures (G3, `analysis.py:507-516`). [verified: read]
    - The dispatching session's two probes ran 16 replicates at 8 workers, floor 0 and both alphas. They took 6.7 s wall at 30 fixtures and 20.3 s at 126. [verified: the dispatching session's runs this session, handed over]
    - staff-sdet measured about 1.8 s per replicate on one worker at 126 fixtures. It extrapolated the earlier all-4,000 design to 20 to 25 CPU-hours. [verified: staff-sdet's probe, handed over; its total is an extrapolation]
    - staff-sdet and staff-platform-engineer each re-derived about 9 to 10 CPU-hours for the six invocations, from the 1.8 s figure scaled by kept count. [unverified: arithmetic, not run]
    - Scaled linearly in replicates and kept count at `--workers 4`, the six invocations take several wall-hours together. The most pessimistic scaling, from the wall-time probes with their fixed costs included, puts the costliest invocation under 2 wall-hours. [unverified: a rough extrapolation, not run]
21. The defect list holds 39 defects on 9 fixtures in the code gate, 5 on 2 in the markdown gate, and 44 on 10 distinct fixtures across both. [verified: the dispatching session's count this session, handed over; Verification step 4 recounts it at the pin] The gates' 9 and 2 fixtures sum to 11 against 10 distinct, so one fixture carries defects in both gates. [verified: arithmetic on those counts]
22. `analyze` decides precision with the paired cluster bootstrap (`analysis.py:733-751`). A later arm with a gate below `n_min` (`run_review_bench.py:1677`) cannot be certified. Its outcome is inconclusive, or not-certified when a test fails. `gate_outcome` returns fail before it reads the short flag (`analysis.py:767-780`), and any failing gate makes the arm not-certified (`:795-796`). [verified: read of those lines]
23. At floor 0, each fixture is kept independently with probability about 0.96 at the default scale and 0.75 at 0.25. So the mean kept count is about 0.96 and 0.75 times the fixture count. [verified: `.claude/plans/sparse-findings-sweep.md` rows 9 and 24; each fixture draws its own latents (`calibrate.py:321-322`)] That puts (c)'s 40-fixture cell near 30 kept fixtures, and it sets the histogram sizes in Critical files' estimate.
24. `docs/reports/README.md` asks for a dated `findings.md` with its baseline commit pinned in the header and a row added newest first (`:33-37`). It allows one later edit, a dated Status section (`:8-14`). [verified: read]
25. The share columns follow the denominator rule in `.claude/plans/sparse-findings-sweep.md` row 25, whose fields cover every figure M4 names. [verified: read of that row against `calibrate.py:552-582`]
26. This plan's projected diff stands, not split into smaller PRs: [engineer-verified: "Proceed anyway"]. The size question it answered put the diff at about 2,050 lines, about 1,870 of them in the evidence files. Size breakdown gives the current projection.
27. The `--out` files (six after row 29's split) are committed as the report's evidence: [engineer-verified: "Commit the raw JSON (Recommended)"]. It answered whether to commit the raw files or only the commands and settings. The label's wording about readers checking figures and about a check script was the session's description, not the engineer's. [unverified: that description]
28. Running the sweeps on this machine, after a hold: [engineer-verified: "Yeah, I think it can run here. I think that makes sense but I think you need to park until I'm able to clear some resources on this machine"]. The quote covers running the sweeps here and parking them until the engineer clears resources. The settings that carry it out are the session's proposal, which the engineer did not pick by label: 4,000 replicates up to 40 fixtures, 1,000 at 60 and 126, `--workers 4`, and each sweep as a separate background job. [unverified: the session's proposal] This plan keeps them, except that each invocation, not each sweep, is one job (row 30).
29. `--replicates` takes one value per invocation (`run_review_bench.py:2333`, `calibrate.py:105`), and `cell_jobs` gives every cell that count (`calibrate.py:505-515`). So a sweep with two replicate counts runs as two invocations. [verified: read]
    - The replicate seed omits the replicate count (`calibrate.py:459-470`), and the solver takes none (`:283-285`). So replicate i of a cell draws the same data whichever invocation runs it, and the split changes no draw. [verified: read]
    - Each row's `cells_planned` is its own invocation's cell count (`:608`): 12 in an `-r4000` file and 4 in an `-r1000` file. [verified: read]
30. Each invocation runs as a background Bash job, because a foreground call stops at 10 minutes. [verified: staff-sdet's finding, handed over]
    - `timeout` runs itself and its child in a new process group, so a signal to the job's shell or its group misses them. SIGTERM sent to `timeout` reaches its child, which `venv-run.sh` execs into Python (`scripts/venv-run.sh:52`). [verified: staff-platform-engineer's `nice timeout` run on coreutils 9.4, handed over, and read] `run_review_bench.py` turns SIGTERM into an interrupt (`:2410`). The interrupt stops the pool's workers, and `--out` keeps every finished cell (`calibrate.py:590-596`, `:617-620`). [verified: read]
    - `timeout` signals its whole process group, so the pool's workers get SIGTERM with Python. [verified: staff-platform-engineer's run on a stand-in process tree, handed over] Interpreter exit joins the pool's manager thread, which joins each worker (`concurrent/futures/process.py:98-112`, `:661-664`, in the venv's 3.14.10 stdlib). [verified: read]
    - M2's pattern also matches another worktree's identical `calibrate` command on the same machine. While this job runs, its own `timeout` always matches, so a single match is this job's. `^timeout` keeps the pattern from matching the shell that runs `pgrep`. [verified: staff-platform-engineer's run of `nice timeout 20 sleep 3`, handed over]
    - `timeout`'s exit status of 124 at its bound, the SIGKILL `-k` sends a minute after it, and how the harness's own stop signals a background job were not checked here. [unverified]
    - A background job's completion notice reaches the session that started it. Whether a job outlives the return of a dispatched subagent that started it is unknown, so the session runs M2 itself (Critical files). [unverified]
31. `evals/review_bench/defects.json` holds 132 lines with a 40-character hex run, which the hook's long-hex detector matches (`_lib.sh:4985`). Those lines are in the public history. [verified: Grep count this session] The ciso-reviewer dated the detector before that file's commit with `git log -S`. [verified: the ciso-reviewer's run, handed over] Why the gate did not stop them is undetermined. [unverified: cause] So this plan treats the gate as a backstop to step 5, not as the redaction check.
32. Step 5's detector scan matches every string the hook's five structural detectors match (`_lib.sh:4969-5010`), and it adds the hook's tracker-ID shape (`deny-private-project-refs.sh:37`). [verified: read of each detector against its step 5 pattern]
    - Its patterns are broader: any dotted run of four numbers, not only private and loopback ranges, and an SSH key name with no boundary around it.
    - Neither the detector scan nor the policy scan matches a line of `docs/reports/README.md` as it stands. [verified: read, not run]
33. The harness does not always show a command's nonzero exit: `git diff --quiet` exiting 1 returned no output, while `false` showed its exit code. [verified: staff-platform-engineer's runs this session, handed over] So M1's check, M3's script and step 5's scans each show a failure in their output.
34. Step 5 runs no scan beyond its detector and policy scans: [engineer-verified: "I don't see why we need heavier scans"]. It answered whether step 5 should add the heavier redaction scans that Approach's Alternatives sets aside.
35. The hook's blocklist tier runs only when the private-projects blocklist file is populated. The tier is opt-in (`docs/private-project-redaction.md:52`), and the hook skips it when no blocklist file is readable (`claude/.claude/hooks/deny-private-project-refs.sh:950-959`). [verified: ciso-reviewer's read, handed over]
36. No power cell in the six evidence files reaches 0.8. Each sweep's highest is at 126 fixtures and alpha 0.025: 0.396 in (a), 0.453 in (b) and 0.113 in (c). [verified: recipe 1 run on the six evidence files this session]
    - At every shared fixture count and both alphas, the power gap between (a) and (c) exceeds the gap between (a) and (b), apart from the structural zeros at 6 fixtures and alpha 0.0125. The margin is narrowest at 12 fixtures and alpha 0.0125: 0.01625 against 0.0155. [verified: a jq comparison over the six evidence files this session]
    - 13 of (a)'s 16 false-adopt cells (the `true_difference` -0.05 rows at both alphas), 12 of (b)'s and 10 of (c)'s exceed their alpha. The highest are 0.03875 at alpha 0.025, (a) at 20 fixtures, and 0.02075 at 0.0125, (a) at 24. [verified: jq over the six evidence files this session, testing the sign of `.sign_flip_adopt_rate - .alpha`]
    - Three cells pass row 8's call-out bound: (a) at 20 fixtures and alpha 0.025, (a) at 24 and 0.0125, and (b) at 12 and 0.0125. Each is its sweep's highest false-adopt rate at its alpha. [verified: the same jq run, with the bound unrounded]
    - Why the false-adopt rates sit above alpha is undetermined. [unverified: cause]
    - Stating these findings in the report: [engineer-verified: "Sure plan edit makes sense"], answering the dispatching session's relay of plan-architect's suggested plan change. The change's content is plan-architect's, not the engineer's. [unverified: plan-architect's suggestion]
37. Floor 1 adds one finding to each arm's total at every fixture (`calibrate.py:379-380`). So the control differs from (a) in finding volume as well as in kept fixtures. [verified: read of those lines this session]
38. The sweeps ran on 2026-12-31. [verified: this session's listing of `docs/reports/2026-12-31-sparse-findings-sweep/evidence/` shows all six files last modified on Dec 31, the date the dispatching session relays] The report directory takes the run date: [engineer-verified: "Rename directory date to run date. Use sensible naming conventions please"]. M4's header already dates the report by its run date, so M5's Date column takes it too.

## Critical files

- `docs/reports/2026-12-31-sparse-findings-sweep/findings.md`, new: M4. Reuse the 2026-11-19 comment-docstring study's header lines and recipe layout (`docs/reports/2026-11-19-comment-docstring-study/findings.md:13-17`, `:53-67`).
- `docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-r4000.json` and `floor0-r1000.json`, new: sweep (a)'s two `--out` files as written.
- `docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor1-r4000.json` and `floor1-r1000.json`, new: sweep (b)'s.
- `docs/reports/2026-12-31-sparse-findings-sweep/evidence/floor0-scale0.25-r4000.json` and `floor0-scale0.25-r1000.json`, new: sweep (c)'s.
- `docs/reports/README.md`: M5's one row.
- This plan file.

The directory takes the sweeps' run date, 2026-12-31 (row 38).

Not committed, all under the gitignored `evals/review_bench/.local/sparse-findings-sweep/`: M3's script, its negative-control copies of the report, Verification step 4's saved output, and the stdout and stderr captures.

Reuse: the `calibrate` CLI as merged, with no code change, and `.claude/plans/sparse-findings-sweep.md` row 25's denominator rule.

Dispatch split:
- After the engineer's go-ahead (row 28), the session itself runs M1's first check, then M2, then M1's second check. Row 30 is why the session, not a dispatch, runs them.
- Then one `code-writer` dispatch runs Verification step 4 first, because M3 reads its output. It then runs M3 through M5, then Verification steps 2, 3 and 5 through 7. It is not split further, because the report's tables and prose depend on the sweeps' output and M3 reads both.

Size breakdown:
- The six evidence files come to about 1,860 lines: about 625 for (a)'s two, 470 for (b)'s and 765 for (c)'s.
  - `json.dumps(rows, indent=2)` (`calibrate.py:610`) gives each row 29 lines and each file 2 more.
  - A floor-0 row adds 3 lines plus one per histogram key, and a scale-0.25 row adds 1 (row 23 sets the key counts).
  - At 1,000 replicates the 60- and 126-fixture histograms span slightly fewer kept counts than at 4,000.
- `findings.md` comes to about 210 lines (170 to 290).
- The README gains 1 line.
- This plan file comes to about 350 lines.

Projected diff: about 2,070 added lines without this plan file, within 1,900 to 2,300, and no deletions. With it, about 2,420.

## Verification

1. M1's command prints nothing at each point M1 names.
2. After M4, the check script runs on three negative controls, then on the real report. A run passes only when its last line equals `PASS`. Any other ending, a traceback or empty output included, is a failure.
   - Each control is a scratch copy of `findings.md`. It counts only when its last line starts with `FAIL` and names the check its change targets:
     - one rate digit changed: the whole-line presence check;
     - one table row moved under another table's heading: the block-contiguity check;
     - one `--finding-floor` dropped from a "What ran" command: the command comparison.
   - A control that ends otherwise marks a check to fix before the real run counts.
   - Then `scripts/venv-run.sh python3 evals/review_bench/.local/sparse-findings-sweep/check_report.py docs/reports/2026-12-31-sparse-findings-sweep/findings.md` passes, which includes M3's recipe check.
   - That run and step 3's hand read count only against the final text of `findings.md`, and both rerun after any later edit to it, a `/code-review` fix included.
3. By hand, each of M4's twelve read-off lines agrees with recipe 1's output on its sweep's two files: the `true_difference` 0.0 rows for a power line, the -0.05 rows for a false-adopt line. Each numeric token the script prints from a line it did not render traces to one of these sources. A disagreement, or a token that traces to none, is a defect to fix in `findings.md`.
   - Recipe 1's output on the six evidence files, for In plain terms' findings statement: its rates, and its counts of false-adopt cells above alpha (row 36).
   - The sweep settings: k = 1, both alphas, delta 0.05, scale 0.25, floors 0 and 1, 4,000 and 1,000 replicates, seed 0, 100,000 flips, the fixture counts, and 12 and 4 cells per file.
   - Row 15's 6 and 7, the floor's 20, and the exact cap's 20 (`analysis.py:47`).
   - `n_min`'s 80% power and its 5-point margin (`analysis.py:43`, `:73-77`).
   - Row 21's defect counts, checked against step 4's output, and the 11 that the shared fixture explains.
   - The one-arm-only shares in `.claude/plans/sparse-findings-sweep.md` rows 9 and 24.
   - The 0.8 power target, the two-standard-error flag, sqrt(2), and row 18's 40 and 4 findings.
   - Dates, the pin's prefix and PR numbers, checked against row 5 and the run date.
   - Each `file:line` citation, opened to confirm the line holds what the report says of it.
4. The defect recount at the pin writes exactly three lines to `evals/review_bench/.local/sparse-findings-sweep/defect-recount.txt`: `code: 39 defects on 9 fixtures`, `markdown: 5 defects on 2 fixtures` and `both gates: 44 defects on 10 fixtures`. If `jq` is absent, stop and report rather than install it.

```sh
git show d5d3ffd139ba:evals/review_bench/defects.json | jq -r 'def gate: if .file_is_markdown then (if .source == "szz" then "secondary" else "markdown" end) elif .source == "pr-comment" then "secondary" else "code" end; [.[] | select(gate != "secondary") | {gate: gate, fixture: (.base_commit + ".." + .head_commit)}] | (group_by(.gate)[] | "\(.[0].gate): \(length) defects on \(map(.fixture) | unique | length) fixtures"), "both gates: \(length) defects on \(map(.fixture) | unique | length) fixtures"' > evals/review_bench/.local/sparse-findings-sweep/defect-recount.txt
```

5. Redaction, against G2 and `docs/private-project-redaction.md`.
   - Each scan's pass condition is no output, apart from matches confirmed by hand as below.
   - A scan counts only if `git ls-files -co --exclude-standard --` on that scan's own pathspec lists `findings.md`, all six evidence files and the README, plus this plan file for the detector scan.
   - Rerun the detector and policy scans after any edit to a file they cover, a `/code-review` fix included.
   - The detector scan covers the report directory, the README and this plan file (row 32).
   - Its known false positives are a tracker ID whose prefix is on the hook's allowlist (`deny-private-project-refs.sh:521`) and a filename whose middle dot-segment is `local`. Row 5's `GH-` commit title is one such match today. Confirm such a match by hand. Any other match is a defect to fix before commit.

```sh
git grep --untracked -nE -e '[0-9a-fA-F]{32,}' -e '[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-' -e '[0-9]+(\.[0-9]+){3}' -e '/(home|Users)/[A-Za-z0-9_.-]' -e '[.]ssh/' -e 'id_(rsa|dsa|ecdsa|ed25519)' -e '[A-Za-z0-9.-]\.(internal|corp|lan|intranet|private|local)\b' -e '[A-Z]{2,}-[0-9]+' -- docs/reports/2026-12-31-sparse-findings-sweep docs/reports/README.md .claude/plans/sparse-findings-sweep-report.md
```

   - The policy scan checks M4's no-timing and no-machine-identifier rule. It covers the report directory and the README only, because the rule covers the report and its evidence only. A match that is a timing figure, worker count, host or OS name is a defect to fix before commit. Any other match passes after a by-hand check.

```sh
git grep --untracked -niE -e '[0-9] ?(s|ms|min|mins|minutes?|h|hrs?|hours?|sec|secs|seconds?)\b' -e 'wall|elapsed|cpu|--workers|[0-9] workers?|hours?|minutes?|overnight' -e 'linux|darwin|macos|windows|ubuntu|x86_64|aarch64|arm64' -- docs/reports/2026-12-31-sparse-findings-sweep docs/reports/README.md
```

   - The hook is a backstop to these scans, not a substitute (rows 12 and 31).
   - By hand, over the report, the README row, this plan, the commit message, the PR body and every PR reply: no hash past the 12-character prefix, no absolute path, no private-project name, no email address, no internal tool name and no URL to a private resource (rows 11 and 13).
   - By hand, over the report, its evidence and the README row: every figure is synthetic or a count of this repository's committed files (row 13).
   - If a hook denies a scan's command, stop and report the denial rather than reshape the pattern.
6. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. For this diff it selects the hooks and skills tests (row 12).
7. `git status --porcelain --untracked-files=all` lists only Critical files' paths. No `.tmp-` file from an interrupted write remains in `evidence/` (`evals/review_bench/defects.py:226`).

## Out of scope

- **Any code change**, including wiring the sign-flip statistic, the verdict floor or any constant into `analyze`, and editing `calibrate` (Context).
- **Growing the defect list, any real benchmark or judge run, and any model spend** (Context).
- **Deciding how the verdict floor relates to `n_min`.** The report states it as the engineer's open decision (Context).
- **Sweeps beyond the three**: a floor-1 control at scale 0.25, other k values, concentrated harm, an over-cap share below 1, other seeds, and a 2-fixture cell (Approach).
- **4,000 replicates at 60 and 126 fixtures** (Approach, row 28).
- **Rates split by kept count.** `.claude/plans/sparse-findings-sweep.md` Out of scope leaves them without a consumer, and none has appeared.
- **Discussing the t-interval rates**, which stay in the evidence.
- **Committing M3's script, its negative-control copies, the defect-recount capture, or any stdout or stderr capture.**
- **A `.rgignore` entry for the new `evidence/`** (Approach).
- **A reproduction run from a worktree at the pin** (Approach).
- **Editing `.claude/plans/measure-review-quality.md`, `.claude/plans/decision-statistics-calibrate.md` or `.claude/plans/sparse-findings-calibration.md`**, the dispatching session's constraint [unverified: session constraint], **or `.claude/plans/sparse-findings-sweep.md`**, PR 3's merged plan.
