# Contributing to claude-config

`claude-config` is a public repo. Every commit, skill body, commit message, and PR description ships to anyone with the URL. Hooks enforce parts of the contribution workflow.

## Contribution workflow

The skills form a sequential pipeline, and hooks gate several of the transitions between them. See the [workflow diagram in the README](./README.md#workflow) for the full pipeline and which hook gates each transition.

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

See [Tests in the README](./README.md#tests) for setup and commands. Run tests and lint before opening a PR. Both must pass before review.

`./install-dev.sh` builds `.venv` on the `python-version` pin in `.github/workflows/tests.yml`, and installs no Python for you. `claude/.claude/tests/test_ci_python_matches_dev_interpreter.py` fails when the interpreter running the suite differs from the pin:

- A worktree branch whose pin differs from main stays red on the parity test until the branch is updated from main or its pin change lands.
- A pin bump is verified by CI's run on the new minor, or by a `.venv` you build by hand.

ShellCheck takes no flags on the command line; they live in the repo-root
`.shellcheckrc`, so CI, the README command, and any editor integration agree.

The `.venv` lives only in the main checkout's root, and linked worktrees never inherit it. `scripts/venv-run.sh <tool> [args...]` finds that `.venv` through git and runs `<tool>` from it, so the README's `scripts/venv-run.sh` commands work unchanged at any depth. Run them from the root of the main checkout or of a linked worktree, since they are cwd-relative.

The suite runs under `pytest-xdist` (`-n auto`) by default; pass `-n0` to run serially for `-s` / `--pdb` / `-x` debugging.

Test trees under `claude/.claude/` that carry their own `conftest.py` are Python packages, so each tree's conftest resolves to a distinct module name. [`.claude/rules/test-tree-packaging.md`](./.claude/rules/test-tree-packaging.md) states what a new tree must add; [`claude/.claude/tests/test_pytest_collection_config.py`](./claude/.claude/tests/test_pytest_collection_config.py) enforces it.

Cap a direct `scripts/venv-run.sh pytest <file>` run at 2 workers. Pass `-n 2` after the path, or export `PYTEST_XDIST_AUTO_NUM_WORKERS=2` before starting the agent session, because a running session does not see a later export.

CI and contributors use the `requirements-dev.txt` pins. `.github/workflows/tests.yml` runs pytest in two passes: a parallel pass for everything not marked `timing`, and a serial pass for the `timing` tests. To reproduce a serial-pass failure locally, run `scripts/venv-run.sh pytest <file> -m timing -n0`.

The macOS workflow, `.github/workflows/macos-gate-tests.yml`, does not gate pull requests.

`.github/workflows/fresh-install.yml` runs the Ubuntu package block and the Quickstart block in a new `ubuntu:24.04` container, then runs `./install.sh` again and checks what was installed. The workflow runs the code-review gate's hook script directly, so it does not cover Claude Code's own hook dispatch. It is not a required check.

`.github/workflows/wsl-install.yml` runs the same install and checks in a new Ubuntu 24.04 WSL2 distro on a Windows runner, and repeats the gate check on a repository under `/mnt/c`. It is not a required check.

For the local dev loop, `select-tests.py` runs the tests picked from your changed files and leaves the rest to CI:

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
```

- It prints as `left to CI` each changed path for which it selects no test, or leaves out a selected one.
- Name other test files as arguments to run them too.
- It runs `timing` tests in a second, serial pass. Pass `-n 0` for a single pass, which `--lf` needs for an exact rerun.
- A two-pass run skips tests marked `saturates_cpu`. Pass `-n 0 -m saturates_cpu` to run them.

`select-tests.py` is the required local command for agents, including in `/ready-for-review`. CI's `tests` check runs the suite on every PR and main push, except a change limited to the documentation and license files that `tests.yml` lists. Its Linux runners also skip the macOS-only and below-floor-bash cases. See [`docs/design-decisions/ci-stays-an-unconditional-full-suite-backstop.md`](docs/design-decisions/ci-stays-an-unconditional-full-suite-backstop.md) and [`docs/design-decisions/local-test-selection-is-name-and-import-only.md`](docs/design-decisions/local-test-selection-is-name-and-import-only.md).

Set `test_selection_tracking = true` in `<config-dir>/claude-config.toml` (off by default) to log the selection outcome and pytest duration of each `select-tests.py` invocation to `<config-dir>/.test-selection-log.jsonl`. Like [`.permission-prompt-log.jsonl`](docs/permission-prompt-tracking.md#known-limitations), the log is append-only with no automatic rotation; trim it manually if disk space or data age is a concern.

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
