# Keep the CI test legs clear of their 30-minute cap

## Context

Bring the CI `test-slice` job back to a safe margin under its `timeout-minutes` cap.
Ask: "The test-slice (parallel) CI job took 27.7 minutes on PR #744 against its 30-minute cap (timeout-minutes in .github/workflows/tests.yml). The last six successful runs of that job on main before the merge took 16.9 to 23.1 minutes; the cause of the difference has not been investigated. Fix this on a new branch."

The cap is a hard failure: a run that crosses it fails the required `tests` check.
The branch already holds a staged, uncommitted split of the parallel leg into `parallel-hooks` and `parallel-rest`.
This plan covers that split and the change to the repo-wide shellcheck test that shortens the remaining long leg.

## Approach

Split the parallel leg in two by directory, and move the repo-wide shellcheck test into the `timing` leg, where it runs one shellcheck process per file, four at a time on a CI runner. `timeout-minutes` stays 30.

On a runner as slow as PR #744's, the estimates are about 11 minutes for `parallel-hooks` and about 16 for `parallel-rest` (row 3). The `timing` leg, now 10 to 11 minutes, reaches an estimated 14 to 18 (row 14). This PR's own CI runs decide whether every leg is clear of the cap (Verification step 4).

**Assumption ledger**

**Root:** A `test-slice` leg that crosses `timeout-minutes: 30` fails the required `tests` check, and the single parallel leg reached 27.7 minutes.

**Givens:**
- G1. A hosted runner's speed changes from run to run. Reason: GitHub owns the hardware a job lands on.
- G2. An `ubuntu-24.04` runner has 4 cores (`nproc` in the CI logs). Reason: GitHub sets the size, and a larger runner is a billing decision outside this plan.

**Mechanisms:**
- **M1. Two parallel legs.** `parallel-hooks` runs `claude/.claude/hooks/`. `parallel-rest` runs the four roots with `--ignore=claude/.claude/hooks/`, so a new test directory lands in a leg without a workflow edit. The staged tests pin that the two selections are complementary. Each leg pays its own setup of about 2.5 minutes (row 3).

  anchors: row1, row3

  Set aside:
  - Raising the cap leaves the run as long as it is and only moves the failure later.
  - More xdist workers cannot help, because 4 workers already share 4 cores (G2).
  - A test-splitting plugin adds a dependency to do what one `--ignore` does.
- **M2. The lint test carries `timing` and `saturates_cpu`.** `timing` takes it out of both parallel legs and into the `-n0` leg, where its processes compete with no xdist worker. `saturates_cpu` keeps it out of the serial pass of a two-pass `select-tests.py` run (row 15), because it keeps up to four cores busy.

  anchors: row2, row4, row14, row15

  Set aside:
  - Leaving the lint in `parallel-hooks` as one process makes that leg at least as long as one test that took 820 s, which neither more workers nor more legs shorten (row 2). M3 covers one test case per file in that leg.
  - A leg for the lint alone adds no waiting, because legs run at the same time. It would leave `timing` at its present length, so the longest leg would be `parallel-rest` at about 16 minutes instead of `timing` at up to 18 (rows 3, 14). On these estimates both clear the cap, and the engineer chose the `timing` leg (row 4). The separate leg is the fallback if Verification step 4 fails.
- **M3. One shellcheck process per file.** A helper in `test_shellcheck.py` lints each file in its own process through a standard-library `ThreadPoolExecutor`. It runs at most four at once, which is the CI runner's core count (G2), so a local run on a larger machine starts no more than CI does (row 15). It returns one entry for every file whose process exits nonzero, a killed one included.

  anchors: row2, row4, row6, row7, row15

  Lighter primitives set aside:
  - One process over every file, as today, is not the parallel check the engineer asked for (row 4). Its 513 to 820 s were measured beside three other busy workers (row 2), and no run has timed it alone.
  - `xargs -0 -n1 -P` mixes the output of parallel children, as its man page warns (row 9), and its single exit status names no file.
  - One test case per file, spread by xdist, cannot run in the `-n0` leg the engineer chose (row 4), because that leg has no workers. In `parallel-hooks`, xdist's default scheduler would give the cases to one or two workers. `--dist worksteal` or `--maxschedchunk` would spread them, but either one changes how every test in that leg is scheduled (row 16).
- **M4. The CI-home check follows the lint.** `TestParallelPassCollectsTheLint` runs the workflow's own pytest command in collect-only mode and fails when the lint is not among the collected tests. It reads the hooks step today, which will no longer hold the lint, so it reads the `timing` step instead. It also fails if the lint loses its `timing` mark.

  anchors: row2, row11
- **M5. The existing mark guard covers the lint too.** `test_the_serial_pass_expression_deselects_the_cpu_saturating_test` is parametrized over both `saturates_cpu` tests. Without it, an edit that drops that mark puts the whole lint back into two-pass local runs and no test fails.

  anchors: row11, row15

**Rows:**
1. Runner speed, not PR #744's tests, explains most of the 27.7 minutes. Test files over 5 s whose test count did not change, `test_shellcheck.py` left out, took 1.67 times as long in that run as in the fast main run and 1.21 times as long as in the slow one. The run's 772 new tests took 92 worker-seconds, about 23 s across 4 workers. [verified: per-test timestamps in the CI logs of jobs 164906367804, 164908357075 and 164909785597, recomputed this session] anchors: root
2. The lint test took 820 s of one worker in PR #744's run, and 513 s and 597 s in the two main runs. The next longest test in PR #744's run took 80 s. [verified: the same logs] anchors: root
3. The leg estimates for a runner as slow as PR #744's. [unverified: no CI run has used the split] anchors: row1
   - Without the lint, `parallel-hooks` holds 1,946 worker-seconds and `parallel-rest` 3,102, or about 487 s and 776 s across 4 workers.
   - The job spent about 150 s outside its test span, which each leg pays again.
4. The engineer's answer to whether to add the parallel shellcheck to this branch in the `timing` leg, planned through `/plan-it` first. [engineer-verified: "Yes add the parallel shell check and plan through plan it"] anchors: root
5. The text shown with that question, in the session's wording, said that the local `select-tests.py` run would stop running the lint, and that CI and the `CLAUDE.md` shell lint command would still run it. [unverified: the session's description, not the engineer's words] anchors: row4 — superseded by row15: that every local `select-tests.py` run stops running the lint
6. Linting one file per process checks what one process over every file checks. `.shellcheckrc` sets `external-sources=true`, so a sourced file is followed whether or not it is on the command line. [verified: `.shellcheckrc:16-21`] The session ran the corpus both ways and neither run printed a finding. [verified: both output files are empty] anchors: row4
7. The cost of running shellchecks at once:
   - One process peaks at about 1.4 GB, over the whole corpus or one file at a time. [verified: the session's `time` records] So 4 at once need at most about 5.5 GB.
   - On synthetic scripts that share a sourced library, a loaded 4-core machine finished 12 lints in 53 s one at a time, 29 s two at a time and 27 s four at a time. [verified: probe run this session] So the plan counts on a speedup of about 2, not 4, which takes 820 s to about 410 s.
   - The speedup and the free memory on a CI runner. [unverified: no CI run has used it]

   anchors: row4
8. The `timing` leg's present CI length has not been read. [unverified] The one figure at hand is a local serial pass of 588 s on a heavily loaded machine (`.claude/plans/select-tests-serial-timing.md`, row 77). anchors: root — superseded by row14: that the leg's CI length has not been read, and that the local figure is the only one
9. GNU `xargs -P` output is "very likely mixed up" unless the processes cooperate. [verified: `man xargs`] anchors: row4
10. xdist's `load` scheduler sends each worker a run of consecutive tests, sized from the tests still pending. `pyproject.toml` sets no other mode. [verified: `xdist/scheduler/load.py:179-211`, `pyproject.toml:24`] anchors: row2
11. The `timing` step collects the four roots with `-m timing -n0`, so it picks the lint up with no change to its command. [verified: `tests.yml:272`] The guard collects only the cursor-adapter test file, so it neither covers nor breaks on a second `saturates_cpu` test today. [verified: `test_pytest_collection_config.py:283-296`] anchors: row4
12. A `select-tests.py` run whose only `timing` test is the lint still exits 0. The serial pass collects nothing and exits 5, and the merge defers to the parallel pass's code. [verified: `_timing_split.py:280-290`, pinned by `test_timing_split.py:486`] anchors: row5
13. `macos-gate-tests.yml` runs `test_shellcheck.py` in its own parallel and serial passes, so the lint moves to its serial pass with no edit. This PR does not trigger that workflow. [verified: `macos-gate-tests.yml:16-19,102-112`] `test_ci_macos_gate_workflow.py` collects without `-m`, so the marks do not change what it sees. [verified: `test_ci_macos_gate_workflow.py:399`] anchors: row4
14. The `timing` leg's length:
    - The job took 10.1 to 11.2 minutes in the last six successful `main` runs. [verified: `gh run list --workflow tests.yml --branch main --status success --limit 6`, then `gh run view <id> --json jobs`, run this session]
    - The lint adds about half of its 513 to 820 s (rows 2, 7), so the leg reaches an estimated 14 to 18 minutes. [unverified: no CI run has used it]

    anchors: row2, row7
15. Only a two-pass `select-tests.py` run leaves the lint out.
    - A one-pass run executes it when `test_shellcheck.py` is selected. `-n 0`, one worker or fewer, a bare `--` and an `@file` argument each make the run one-pass. A direct `pytest` run of that file or its directory executes it too. [verified: `_timing_split.py:120-139,226-236`]
    - One worker per host core would start one process of up to 1.4 GB (row 7) per core in those runs. `os.process_cpu_count()` returns only the CPUs the process may use. [verified: its docstring on Python 3.14, which `pyproject.toml:3` targets]

    anchors: row4, row7
16. xdist's scheduling options:
    - `--dist worksteal` and `--maxschedchunk` are options of a whole pytest run. [verified: `xdist/plugin.py:110,211` in xdist 3.8.0]
    - The default scheduler sends a worker up to an eighth of the remaining tests at once when there are four workers. [verified: `xdist/scheduler/load.py:195-207`]
    - The lint sits at about test 17,700 of 20,500 in the hooks leg, so that eighth is about 350 tests, more than the roughly 165 shell files. [unverified: the position comes from a reviewer's replay of CI logs]

    anchors: row4, row10
17. The macOS workflow can run on this branch before merge through its `workflow_dispatch` trigger. [verified: `macos-gate-tests.yml:14`] The job's present length and the lint's memory use on that runner have not been read. [unverified] anchors: row13

**Who sees the change:** contributors to this repository only. No hook, skill or setting that a stow consumer runs elsewhere changes.

## Critical files

One `code-writer` dispatch covers the unstaged work, because the marks, the helper and the checks that read them share one context. The first seven files already hold staged edits that stay as they are except where an item says otherwise.

- `.github/workflows/tests.yml`: **modify.** Staged: the three legs and their steps. Delete the comment line saying that `test_shellcheck.py` runs one shellcheck process over every file, which M3 makes false. No step or command changes.
- `claude/.claude/tests/ci_test_step_names.py`: **create (staged).** Two further edits:
  - Add a constant for the `timing` step's name, because two test files will now look it up.
  - Correct the docstring, because it says the names are only the parallel steps'.
- `claude/.claude/tests/test_ci_workflow_gates.py`: **modify.** Staged: the expected legs and steps. Use the new constant where the `timing` step's name is written out in the expected steps and in `_rest_and_timing_pytest_steps`.
- `claude/.claude/tests/test_ci_path_filter.py`: **modify.** Staged: the collection probe reads the hooks step. Under M4:
  - read the `timing` step and require `-m timing` and `-n0` on its pytest line;
  - rename the class, the test and the argv helper, and correct the docstring and failure messages, so that none says "parallel" or "hooks leg";
  - take the lint's node ID from `pytest_node_ids.py`.
- `claude/.claude/scripts/tests/test_select_tests.py`: **modify (staged).** No further edit.
- `claude/.claude/hooks/tests/test_git_floor.py`: **modify (staged).** No further edit.
- `claude/.claude/hooks/tests/test_shfmt_version.py`: **modify (staged).** No further edit.
- `claude/.claude/hooks/tests/test_shellcheck.py`: **modify.**
  - Add the helper M3 describes. It takes the shellcheck binary and the files as arguments, and reuses the `-f gcc` format and the `REPO_ROOT` working directory.
    - Any nonzero status makes an entry, with or without output. An entry holds the path, the exit status, stdout and stderr.
    - The helper reads every result, so an `OSError` from a process that cannot start fails the lint.
    - A small function sets the number of workers to `os.process_cpu_count()`, with a ceiling of 4 and a fallback of 1.
  - `test_all_discovered_files_pass_shellcheck` gains both marks, calls the helper, and fails with every returned entry. Its non-empty check on the file list stays. Unlike the other `saturates_cpu` test, it does not skip itself in an xdist worker, because its process count has a ceiling.
  - Add four unmarked tests:
    - With `_discovered_files` patched to return one clean script and one with the SC2006 defect, the lint test's own body fails and names only the bad file and SC2006. It can share the defective script's text with the test beside it in `TestGateActuallyBites`.
    - With a stub script as the binary and more than four files, the helper returns exactly the three failing ones, each under its own path and status. None of the three comes first in the list, and at least one comes after the fourth file. One kills itself with a signal and prints nothing, one exits nonzero and prints nothing, and one exits nonzero and writes only to stderr, which its entry includes.
    - With a binary path that does not exist, the helper raises `OSError`.
    - The worker count is 4 when 64 CPUs are usable and 2 when 2 are.
- `claude/.claude/tests/pytest_node_ids.py`: **modify.** Add the lint's node ID as a constant, because two test files now need the same value.
- `claude/.claude/tests/test_pytest_collection_config.py`: **modify.** Parametrize the guard over the two node IDs (M5), and take each file from the part before `::`. Correct the class docstring and the failure message, which speak of one CPU-saturating test.
- `pyproject.toml`: **modify.** Correct the `saturates_cpu` marker's text, which says such a test starts one busy process per CPU core. The lint starts at most four.
- `claude/.claude/scripts/_timing_split.py`: **modify.** Correct the same statement in the comment at `:21-22`.
- `CHANGELOG.md`: **modify.** One entry under `Unreleased`, `Changed`. It states that CI runs three test legs, that the repo-wide shellcheck test runs in the `timing` leg with one process per file, and that a two-pass `select-tests.py` run no longer runs that test. For linting the shell files locally, it gives the shell lint command that `CLAUDE.md` and `README.md` list.

Checked and left alone:
- `CONTRIBUTING.md:72` already gives the command that runs the `saturates_cpu` tests among the selected files.
- The comment at `_named_tests.py:299` leaves `test_shellcheck.py` to CI because it lints every shell file. That stays true of a one-pass run (row 15).

Projected diff: about 390 changed lines

## Verification

1. Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`, with its output in a file. It exits 0. That covers the four new tests in `test_shellcheck.py`, and the guard's lint case, which shows that the serial pass leaves the lint out.
2. Show that the two checks on the marks fail when they should. For each temporary edit below, make the edit to the lint test, run `scripts/venv-run.sh pytest claude/.claude/tests/test_ci_path_filter.py claude/.claude/tests/test_pytest_collection_config.py -n 2 -k "lint or serial_pass_expression"`, and restore the lint test before the next one.
   - Without `saturates_cpu`, the guard's lint case is in the list of failures (M5).
   - Without `timing`, the CI-home check is in the list of failures (M4). The guard's lint case fails here too, so a failing command alone does not show that the CI-home check ran.

   If the renamed tests no longer match those `-k` words, use words that match them.
3. Run `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`. It exits 0.
4. Read each leg's start and end times from three CI runs of `tests.yml` that hold this change, because each leg gets a new runner in every run. `gh run rerun <run-id>` gives a further run, and `gh run view <run-id> --attempt <n> --json jobs` gives its times.
   - The `tests` check is green, and the lint shows as passed in the `timing` leg's log and appears in neither parallel leg's.
   - The slowest of each leg's three times is under 21 minutes. PR #744's runner took 1.21 times as long as the slow main run (row 1). So a leg that takes 21 minutes on a runner like that main run's takes about 25.4 on one like PR #744's, which leaves about 4.6 minutes under the cap.
   - If a leg's slowest time is 21 minutes or more, tell the engineer the per-leg times before signaling the PR ready. For the `timing` leg, the fallback is a leg for the lint alone (M2).
   - The PR body marks the figures of rows 3, 7 and 14 as estimates until these runs replace them. It then gives all three times for each leg, because three fast runners in a row would hide a slow leg.
5. Before signaling the PR ready, run the macOS job on the branch with `gh workflow run macos-gate-tests.yml --ref ci-parallel-slice-duration`. Read its duration, and the lint's result in its serial pass.
   - The job is green and the lint shows as passed.
   - The PR body gives the job's duration beside that of the latest successful `main` run.
   - If the job fails, tell the engineer before signaling the PR ready.

The lint itself first runs in CI. A local run starts up to four shellchecks at up to 1.4 GB each, and this repo cites CI's `tests` check for a whole-repo claim (`CLAUDE.md` § "Commands").

## Out of scope

- **`timeout-minutes`.** It stays 30, because the fix is shorter legs.
- **Making each lint cheaper,** for example by not following the sourced libraries again for every hook. That would change what the lint checks.
- **The contributor lint command** in `CLAUDE.md` and `README.md`, which stays one process.
- **Runner size and runner speed** (G1, G2).
- **Shortening the macOS gate job.** The lint moves to that job's serial pass (row 13). The job has a 45-minute cap and does not gate pull requests. Verification step 5 reads the effect before merge.
- **A timeout on each shellcheck process.** No hang has been recorded, and the leg's cap already ends one.
