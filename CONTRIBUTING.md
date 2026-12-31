# Contributing to claude-config

`claude-config` is a public repo. Every commit, skill body, commit message, and PR description ships to anyone with the URL. The contribution workflow is enforced by hooks — steps cannot be skipped.

## Contribution workflow

The skills form a sequential pipeline enforced by hooks — steps cannot be skipped. See the [workflow diagram in the README](./README.md#workflow) for the full pipeline and which hook gates each transition.

## Worktrees

Non-read-only git operations (`commit`, `push`, `rebase`, etc.) must run inside a linked git worktree, not the main working tree. Create one before starting work on a feature or fix:

```bash
git worktree add .claude/worktrees/my-feature -b my-feature
cd .claude/worktrees/my-feature
# work happens here
```

See [Worktree enforcement in the README](./README.md#worktree-enforcement) for the reasoning.

## Optional nudges

A few advisory hooks are opt-in and dormant until a contributor explicitly arms them. `nudge-error-mode-analysis.sh` watches for accumulated in-session friction (hook denials, failed test runs, corrections) and suggests running `/error-mode-analysis` once a backtested threshold is crossed. See [`docs/error-mode-nudge.md`](./docs/error-mode-nudge.md) for how to enable and disable it, what it does, and known limitations.

## AI agents don't merge their own PRs

An AI agent never merges a PR, by any route, including one it opened itself. The maintainer merges.

## Redaction

This repo is public. Do not commit anything that identifies a private project, organization, engagement, or codebase. See [Private-project redaction in the README](./README.md#private-project-redaction) and the "Redact private-project-identifying content" rule in [`CLAUDE.md`](./CLAUDE.md).

`deny-private-project-refs.sh` enforces the mechanical categories (tracker IDs, blocklist entries) automatically. Structural fingerprints rely on contributor discipline.

## Tests and lint

See [Tests in the README](./README.md#tests) for setup and commands. Run tests and lint before opening a PR. CI runs them on every PR and main push, and both must pass before review.

`./install-dev.sh` builds `.venv` from the `python<X.Y>` that the `python-version` pin in `.github/workflows/tests.yml` names, and rebuilds a `.venv` on another minor. When it has to create or rebuild `.venv`, it exits with an error if that interpreter is not on PATH, because it installs no Python for you. A healthy `.venv` on the pinned minor needs no such interpreter. `claude/.claude/tests/test_ci_python_matches_dev_interpreter.py` fails when the interpreter running the suite differs from the pin. `./install-dev.sh` reads the pin from the `tests.yml` of the checkout it runs in. Two consequences:

- A worktree branch whose pin differs from main stays red on the parity test until the branch is updated from main or its pin change lands.
- A pin bump is verified by CI's run on the new minor, or by a `.venv` you build by hand.

ShellCheck takes no flags on the command line; they live in the repo-root
`.shellcheckrc`, so CI, the README command, and any editor integration agree.

The `.venv` lives only in the main checkout's root, and linked worktrees never inherit it. `scripts/venv-run.sh <tool> [args...]` finds that `.venv` through git and runs `<tool>` from its `bin/` directory, so the README's `scripts/venv-run.sh` commands work unchanged at any depth. Run them from the root of the main checkout or of a linked worktree, since they are cwd-relative. The wrapper prepends that absolute `.venv/bin` to the tool's `PATH`, so the tool's children resolve bare names such as `python3` and `shellcheck` from the venv before system copies.

The suite runs under `pytest-xdist` (`-n auto`) by default; pass `-n0` to run serially for `-s` / `--pdb` / `-x` debugging.

Test trees under `claude/.claude/` that carry their own `conftest.py` are Python packages, so each tree's conftest resolves to a distinct module name. [`.claude/rules/test-tree-packaging.md`](./.claude/rules/test-tree-packaging.md) states what a new tree must add; [`claude/.claude/tests/test_pytest_collection_config.py`](./claude/.claude/tests/test_pytest_collection_config.py) enforces it.

`-n auto` resolves to the machine's logical CPU count. `select-tests.py` sets `PYTEST_XDIST_AUTO_NUM_WORKERS` itself, to 2, or 1 on a one-CPU machine. Check its stderr line for the count. A direct `scripts/venv-run.sh pytest <file>` run has no such cap; cap it manually:

- Set `PYTEST_XDIST_AUTO_NUM_WORKERS=<N>` in the environment.
  - Checks ahead of xdist's own core-count detection.
  - Applies to both a direct `scripts/venv-run.sh pytest` run and `select-tests.py`.
  - Wins over `select-tests.py`'s own sizing, which defers whenever the variable is already set.
- Or pass `-n <N>` on the command line for a single run. It wins over both. In a `select-tests.py` split run, only the parallel pass honors it (see the split-run list below).
- Use 2 or fewer, the limit `CLAUDE.md` sets for a direct `pytest` run. Check xdist's startup banner to confirm a run picked up the value.
- Agents' Bash-tool subprocesses inherit the environment `claude` had at launch rather than reading the shell live, so export it before starting that session — setting it afterward in a running session's terminal won't reach that session's test runs.

CI runs the same pin set on every PR and main push via `.github/workflows/tests.yml`. It runs pytest in two passes, each a matrix leg of one `test-slice` job: a parallel pass for everything not marked `timing`, and a serial pass for the `timing` tests. The required `tests` job passes only when every leg succeeds. To reproduce a serial-pass failure locally, run `scripts/venv-run.sh pytest <file> -m timing -n0`.

A separate workflow, `.github/workflows/macos-gate-tests.yml`, runs both passes over the hook, `lovable-cloud` plugin and Cursor adapter tests on macOS, daily against `main`. It does not gate pull requests.

`.github/workflows/fresh-install.yml` runs the Ubuntu package block and the Quickstart block in a new `ubuntu:24.04` container, then runs `./install.sh` again and checks what was installed. Before the Quickstart block, the job's script installs Python with `uv`. The workflow runs the code-review gate's hook script directly, so it does not cover Claude Code's own hook dispatch. It runs on a pull request that changes a file its `paths` filter lists, weekly against the latest Claude Code, and by hand, where the `latest_claude` input picks the latest Claude Code instead of the pinned one. It is not a required check.

`.github/workflows/wsl-install.yml` runs the same install and checks in a new Ubuntu 24.04 WSL2 distro on a Windows runner, and repeats the gate check on a repository under `/mnt/c`. It runs on a pull request that changes the workflow, `scripts/ci-fresh-install.sh` or `scripts/_ci-fresh-install-lib.sh`, and by hand. It is not a required check.

For the local dev loop, `select-tests.py` runs only part of the suite and leaves the rest to CI. It computes the changed-file set as the merge-base diff against `origin/main` unioned with your dirty working tree:

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
```

- A changed source file selects the test files named for it, such as `test_marker_lib.py` and `test_marker_script.py` for `marker.sh`. For some files, such as the CI workflow and `settings.json`, an override entry in `_named_tests.py` replaces the name match. A `.sh` file in a `hooks/` directory also selects `test_hook_alignment.py`. No override entry covers an `evals/` module, so an `evals/` module whose tests carry another name selects none of them and is left to CI.
- A changed test file selects itself. A changed test file or helper module also selects the tests that import it. A change to `conftest.py` or `helpers.py` selects none of its importers.
- The code-file-size and ticket-reference checks run whenever anything changed.
- A run takes at most `MAX_SELECTED_TEST_FILES` selected files, besides those two checks. Over that, edited test files are kept first, then the tests a narrower change selected. The rest are left to CI, and the last line says how many ran.
- When the selector cannot read git, it runs the two checks and any files you named, then exits non-zero.
- The selector never falls back to the full suite. Among your arguments it refuses a directory and more than `MAX_SELECTED_TEST_FILES` files.
- On an empty diff, it runs only the `.py` files you name.
- It prints as `left to CI` each changed path for which it runs no test, or not all of the tests it selected. A test that reads a file without being selected for it is not reported.

This is the required local command for agents, including in `/ready-for-review`. CI's `tests` check runs the suite on every PR and main push, except a change limited to the documentation and license files that `tests.yml` lists. Its Linux runners also skip the macOS-only and below-floor-bash cases. See [`docs/design-decisions/ci-stays-an-unconditional-full-suite-backstop.md`](docs/design-decisions/ci-stays-an-unconditional-full-suite-backstop.md) and [`docs/design-decisions/local-test-selection-is-name-and-import-only.md`](docs/design-decisions/local-test-selection-is-name-and-import-only.md).

`select-tests.py` splits a run into two pytest passes, as CI does:

- It runs a parallel pass for everything not marked `timing`, then a serial `-n0` pass for the `timing` tests.
- The serial pass leaves out tests marked `saturates_cpu`, each of which starts one busy process per CPU core. CI's serial step runs them.
  - A split run never runs them, so `-m saturates_cpu` selects nothing in a split run.
  - To run them locally, pass `-n 0 -m saturates_cpu`, which runs one unsplit pass, or run `scripts/venv-run.sh pytest <file> -m timing -n0`. `-n 1 -m saturates_cpu` runs nothing, because the test skips itself inside an xdist worker.
  - A plain `-n 0` run of a selection that includes `test_cursor_adapter_shim_hook_run.py` runs its `saturates_cpu` test.
- The serial pass collects the whole selection and filters it with `-m`.
- Whether a selection holds `timing` tests is read from file text, so the mark must sit in the file pytest collects the test from. `test_pytest_collection_config.py` fails CI when it does not.
- With `--collect-only`/`--co`, a split run prints each pass's share, and the two shares together omit `saturates_cpu` tests. Add `-n 0` for one complete listing.
- A split run adds one more collection of the whole selection plus the serial pass's wall time.
- It skips the serial pass when the parallel pass exits 3 or 4 or is killed by a signal.
- It runs one unsplit pass instead when:
  - your `-n` is 1 or less, since one worker has no sibling workers for the serial pass to protect;
  - `PYTEST_XDIST_AUTO_NUM_WORKERS` is 1 or less, and your `-n`, if any, is `auto` or `logical`;
    - When it is unset, `select-tests.py` sets it to 1 on a one-CPU machine, so that machine runs one pass too.
  - an argument starts with `@`;
  - an argument is a bare `--`;
  - neither a selected file nor a path you pass contains `mark.timing`.
- Your arguments reach both passes, and the serial pass's `-n0` overrides your `-n`. A path or node id that names a selected file is dropped, so that the whole file runs.
- A `-m` you pass combines as `(<expr>) and not timing` and `(<expr>) and timing and not saturates_cpu`. A `-m` inside a flag cluster such as `-vm`, or in `PYTEST_ADDOPTS`, is not recognized, and each pass's own `-m` overrides it.
- It does not read `PYTEST_ADDOPTS` or `--pdb` when it decides whether to split.
- It exits with the first non-zero code, the parallel pass's first. A pass that collected no tests, exit 5, defers to the other unless both did.
- Each pass writes report files such as `--junitxml` once, so the serial pass's file replaces the parallel pass's.
- `--lf` in a split run reads the cache the parallel pass just wrote. Once that pass clears the recorded failures, the serial pass runs every selected timing test. Pass `-n 0` for an exact rerun.
- A run where both passes fail may lose the parallel pass's `tmp_path` directories.
- The serial pass removes only this run's own sibling-worker load, not load from other processes on the machine.
- The interpreter that runs it must be able to import pytest.

Set `test_selection_tracking = true` in `<config-dir>/claude-config.toml` (off by default) to log the selection outcome and pytest duration of each `select-tests.py` invocation that gets past argument checking to `<config-dir>/.test-selection-log.jsonl`. Like [`.permission-prompt-log.jsonl`](docs/permission-prompt-tracking.md#known-limitations), the log is append-only with no automatic rotation; trim it manually if disk space or data age is a concern. Its invocation frequency is structurally higher than that log's, since it appends on each `select-tests.py` run that gets past argument checking rather than only on an interactive permission dialog.

## Skill evals

`evals/run_skill_evals.py` measures each skill's `trigger-cases.json` against
its declared TRIGGER / DO NOT TRIGGER conditions, via one of four per-skill
methods (`runtime`, `description-fidelity`, `behavioral-dispatch`, or
`disposition-fidelity` — the last measures whether a skill's governing rule
text drives the correct review disposition, not whether it triggers). It runs
`claude -p` locally using your Claude subscription auth — no API key, no CI
wiring, no per-token charge on Max plan.

```bash
# Run the 4 pilot skills (runtime, description-fidelity, and behavioral-dispatch):
scripts/venv-run.sh python3 evals/run_skill_evals.py --skill code-review --skill test-conventions --skill test-evaluation --skill subagent-delegation

# Run a single skill after editing its TRIGGER block:
scripts/venv-run.sh python3 evals/run_skill_evals.py --skill <name>
```

See `evals/README.md` for the full usage guide, output format, and how to
add `trigger-cases.json` files for additional skills.

## Skill and agent edits

When editing a `SKILL.md` or a skill part (`claude-skills/skills/<skill>/parts/*.md`), invoke the skill on its own diff before committing. A skill edit can violate the rules it enforces — the skill is the reviewer of its own changes. Run `/skill-review` via the Skill tool and check the diff against its output before staging the file. (`/skill-review` is provided by the `skill-management@claude-config` plugin, auto-enabled after `./install.sh` — see [docs/skills.md — Project-scoped plugins](./docs/skills.md#project-scoped-plugins).)

The same rule applies to agent files (`claude/.claude/agents/*.md`, `plugins/*/agents/*.md`): run `/agent-review` via the Skill tool and check the diff against its output before staging. `/agent-review` is a stowed skill (no plugin install needed) and is dispatcher-invoked by `/code-review`; unlike `/skill-review` it is not hook-enforced (see [README — Workflow](./README.md#workflow) for the asymmetry rationale).

## Forking

A fork copies `.claude/ready-for-review-verification-cache-optin` but not the branch-protection setting it attests to (see [the sentinel file](./.claude/ready-for-review-verification-cache-optin) and [its design doc](./docs/design-decisions/ready-for-review-verification-cache.md)). Verify your fork's own branch protection requires CI before relying on the skip, and delete the file otherwise.

## Contact

Bug reports and feature requests: [GitHub Issues](https://github.com/cordova-strategy/workflow-gates/issues).  
Security disclosures: see [SECURITY.md](./SECURITY.md).
