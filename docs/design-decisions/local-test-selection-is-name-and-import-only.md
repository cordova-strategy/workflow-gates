# Local test selection is by name and import only

*2026-12-23.*

`claude/.claude/scripts/select-tests.py` runs only part of the suite and leaves the rest to CI. The selector never falls back to the full suite. `claude/.claude/scripts/_named_tests.py` picks the test files:

- a changed test file, and the tests that import a changed test or helper module other than `conftest.py` or `helpers.py`;
- the tests named for each changed source file;
- the entries of an override table, for files whose tests carry another name. These include gate arming markers, plugin hook registrations, the Cursor adapter's JSON tables, agent files, and the skills whose tool grant a test pins. An override entry replaces the name match.
- the entries of an added-tests table, on top of what a name or override selects. It adds `test_hook_alignment.py` for each `.sh` file in a `hooks/` directory.

The two repository-wide checks, code file size and ticket references, run whenever anything changed. A changed path that runs no test, or not all of the tests selected for it, is printed as `left to CI`.

A run takes at most `MAX_SELECTED_TEST_FILES` selected files, besides the two checks. Over that, it keeps edited test files first, then the tests a narrower change selected. Cutting at the ceiling does not make the run exit non-zero.

When the selection cannot be computed, the run takes the two checks and any files the caller named, then exits non-zero.

Among the caller's arguments, a directory, a `.py` path that names no file, and more than `MAX_SELECTED_TEST_FILES` files are refused. Nothing else in the caller's input is bounded: an `@file`, `--pyargs` and `PYTEST_ADDOPTS` are not inspected.

This supersedes the invariant that the set of paths for which `select-tests.py` runs no test must stay a subset of CI's `SKIP_REGEX` set, set out in `.claude/plans/select-tests-fallback-audit.md`. A path that no name, import or override leads from now runs only the two checks locally, whether or not CI skips it.

## Why

The selector it replaces mapped source trees to whole test directories, and ran the full suite for an empty diff, a global-trigger path, an unmapped path or a failed git lookup. A local run could therefore approach the full suite. CI's required `tests` check already runs the suite on every pull request that changes a file outside its `SKIP_REGEX` list of documentation and license files, so such a run adds little to what CI reports. Concurrent agent sessions multiply its cost. The check's Linux runners skip the macOS-only and below-floor-bash cases.

## Accepted costs

- A change can break a test that no file name or import links to it, such as a repo-wide lint or a test that reads a document. CI finds it on the pull request instead of before the push.
- An edit to a document, or to a skill body without an override entry, selects no test of its own. No test pins the `allowed-tools` grant of `code-review`, `review-permissions` or `claude-hook-review`.
- An override entry need not list every test that reads its file. CI runs the others, and the path is not printed as `left to CI` on their account.
- The override table holds no `evals/` entry, and the completeness check in `test_named_tests.py` does not scan `evals/`. An `evals/` module whose tests carry another name selects none of them.
- The `tests` check runs on Linux only. A daily macOS run of `main` covers only the hook, `lovable-cloud` plugin and Cursor adapter tests, and does not gate pull requests, for the reason the header of `.github/workflows/macos-gate-tests.yml` gives. A macOS-only gate bug can therefore merge, and can let a gate allow what it should deny until a later run reports it and a fix lands.
- The macOS job runs BSD coreutils apart from `timeout`, `sha256sum` and the `grealpath` fallback in the gates' path resolution, so the gnubin-first PATH that `README.md` § "Requirements" describes is not tested on macOS.
- The macOS job skips cases that run elsewhere, among them:
  - a locale case for a behaviour declared absent from macOS locales: a bracket range or `case` glob that accepts a non-ASCII character;
  - a case for behaviour only GNU `xargs` has: a word past its per-argument limit, and a `-e` or `-E` word that its `echo` swallows;
  - the cases in `test_stow_packages.py` and `test_install_sh_stow_adopt_ignore.py` that run the real `stow`, unless the runner image provides one, because the job installs none.
- Locally, a change to a `.sh` file in a `hooks/` directory selects `test_hook_alignment.py`, which the ceiling can cut and which checks every gate in those directories on bad input, a missing `_lib.sh` and a missing `jq`. A change to a shared library in `claude/.claude/hooks/` does not run the own test files of the gates built on it, and no hook script change runs the Cursor gate matrix.
- `permissions.ask` in this repository prompts for `scripts/venv-run.sh pytest` with no argument, and for one whose first argument is `claude/.claude/` followed by anything else. A command with another first argument, `pytest` with only options, and a direct `.venv/bin/pytest` or `python3 -m pytest` are not matched.
- Concurrent local runs are not capped or serialized. Each run defaults to at most two workers, and a lock would delay runs without making any of them smaller. A preset `PYTEST_XDIST_AUTO_NUM_WORKERS` or an explicit `-n` overrides the default.
- A large selection runs slower at two workers than at one per CPU, and can need a longer command timeout or a background run.

## Revisit

- CI stops running the full suite as a required check.
- Failures that reach CI, and that a broader local run would have caught, become a recurring cost.
- The macOS gate tests start gating pull requests, or stop running.

## Sources

- `.github/workflows/tests.yml` — the required `tests` job, its `SKIP_REGEX` step gate and its `ubuntu-24.04` runners.
- `.github/workflows/macos-gate-tests.yml` — the daily macOS run.
- `.claude/plans/select-tests-fallback-audit.md` — the superseded invariant.
- `ci-stays-an-unconditional-full-suite-backstop.md` — why CI itself stays unselective.
