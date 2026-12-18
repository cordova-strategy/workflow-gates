# claude-config

[![Tests](https://github.com/cordova-strategy/workflow-gates/actions/workflows/tests.yml/badge.svg)](https://github.com/cordova-strategy/workflow-gates/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Works with Claude Code](https://img.shields.io/badge/Works%20with-Claude%20Code-blueviolet)](https://claude.ai/claude-code)

**Status:** stable — actively maintained.

Portable [Claude Code](https://claude.ai/claude-code) global configuration: custom skills, PreToolUse hooks that gate `git commit` and PR-comment flows, and a custom statusline. Runs on any Unix-like system (Linux, macOS, WSL). Managed with [GNU Stow](https://www.gnu.org/software/stow/).

Install it to wire in a set of pre-built hooks that gate commits, pushes, and PR comments until explicit review steps are satisfied; a full contribution pipeline from `/plan-it` through `/respond-pr`; a roster of specialist reviewer agents auto-triggered from code review; and a three-tier private-project redaction system that blocks sensitive identifiers before they land in public commits. See [Philosophy](#philosophy) for the design rationale.

Maintained by [Cordova Strategy](https://cordovastrategy.com).

## Table of Contents

- [Philosophy](#philosophy)
- [Docs](#docs)
- [Quickstart](#quickstart)
  - [Updating after git pull](#updating-after-git-pull)
- [Requirements](#requirements)
- [What this installs](#what-this-installs)
- [Configuration](#configuration)
  - [Worktree enforcement](#worktree-enforcement)
  - [Autonomous shipping](#autonomous-shipping)
  - [PR cost disclosure](#pr-cost-disclosure)
  - [Prose tightening pass](#prose-tightening-pass)
  - [Permission-prompt tracking](#permission-prompt-tracking)
  - [Repo relocation](#repo-relocation)
  - [Private-project redaction](#private-project-redaction)
  - [Auto mode](#auto-mode)
  - [Output preferences](#output-preferences)
  - [Machine-specific overrides](#machine-specific-overrides)
  - [Artifact and Workflow disabled by default](#artifact-and-workflow-disabled-by-default)
- [Context management](#context-management)
- [Tests](#tests)
- [Acknowledgments](#acknowledgments)
- [License](#license)

## Philosophy

### Why this repo exists

Working across a variety of projects from very early stage to enterprise-level, I wanted to use a flexible but predictable setup for Claude Code to help me get through large chunks of work efficiently and cost-effectively: from security audits of vibe-coded codebases to building out standard features, adding testing infrastructure, and enforcing quality against industry-standard, best-practice checklists. I wanted to stop fixing the same errors that AI agents kept encountering and really focus my time on the nuanced technical challenges that need human judgment.

### How this repo is different from others

AI agents are powerful but probabilistic. They will frequently gaslight you, or more fairly put, they will confidently draw incorrect conclusions from prose (even top-class models). Simply stated, unsupervised AI is reliable for summarization but not synthesis. I wanted to add a layer of determinism on top of agents' inherently probabilistic judgment to enforce quality and prevent repetitive errors where I could. To achieve these goals, I added safeguards in this repo with *hooks* and *markers*.

I also wanted to encode industry-standard best practices in this repo. LLMs are trained on the corpus of the internet and are biased by the loudest and most common viewpoints. While the wisdom of the masses can often be directionally correct, it's best to defer to primary sources and scientific thinking, applying the rigor of research and adhering to evidence-based approaches. You'll see those perspectives represented in the content of the *skills* and *instructions* in this repo, with *references* to primary sources that converge on tried-and-true guidelines on how to design and write good software.

### How enforcement complements instructions

Claude Code without enforcement will claim code is done before tests pass, skip the review step when it judges a change "too small," write to the main worktree when a concurrent session is already staged there, and paste project codenames directly into commit messages and PR bodies. `claude-config` makes these mistakes structurally impossible rather than relying on prompt instructions.

A CLAUDE.md instruction says "you should run code-review before committing." A PreToolUse hook says "the commit is denied until code-review ran against this exact diff." This distinction is the core design choice: enforce at the tool-call boundary, not at the prompt layer, because prompt-layer instructions are advisory — the model can disregard them on any change it judges simple enough not to need review.

`claude-config` is a **workflow-enforcement layer** — hooks that gate what Claude can do until explicit review steps are satisfied. It ships a set of bundled Claude Code skills that overlap with its review pipeline disabled by default, so contributors opt in deliberately (see the "Bundled skills disabled by default" section of [docs/skills.md](docs/skills.md)). `claude-config` ships the enforcement harness; hand-rolled `~/.claude/` configs improvise the patterns `claude-config` systematizes: content-addressed review markers, specialist reviewer routing, and three-tier redaction.

## Docs

- [`docs/design-decisions/`](docs/design-decisions/) — one file per non-obvious design decision in this repo (hook-enforced gates, content-addressed review markers, no shared skill partials, project-layer composition via prose-pointer + glob, reviewer persona roster operations, etc.) and the reasoning behind each.
- [`docs/case-studies.md`](docs/case-studies.md) — index of longer-form case studies: individual design decisions examined in depth with primary-source citations.
- [`docs/cursor-adapter.md`](docs/cursor-adapter.md) — the Cursor adapter: what `install`, `uninstall`, `check` and `status` do, what changes in Cursor, and the Recovery steps every shim deny points to.
- [`docs/walkthrough.md`](docs/walkthrough.md) — one full contribution cycle: plan → plan-review → code → code-review → commit → ready-for-review → push → respond-pr, showing each hook firing in sequence.
- **Two `CLAUDE.md` files, plus path-scoped rules.** The repo-root [`CLAUDE.md`](CLAUDE.md) is contributor workflow for this repo (what GitHub renders by default). The stowed [`claude/.claude/CLAUDE.md`](claude/.claude/CLAUDE.md) is the global engineering instructions applied to every Claude Code session on the machine after `./install.sh`. Contributor-workflow instructions that only apply to specific file types live in [`.claude/rules/`](.claude/rules/) instead, Claude Code's native path-scoped rules directory — loaded automatically only when a matching file is opened, rather than every session. The stowed [`claude/.claude/rules/`](claude/.claude/rules/) is the same mechanism applied to the global surface — it installs to `~/.claude/rules/` and applies in every repo the user opens, not just this one.

### Notable patterns

The README below is organized by feature surface (hooks, skills, plugins, scripts). If you came looking for transferable ideas, these are the load-bearing ones:

- **Content-addressed review markers** — a marker's content is a hash of exactly the state that was reviewed (staged diff, plan set, or HEAD sha), and that content is the whole authorization: a re-staged line auto-invalidates the gate without timers or manual reset, while a review still covering the current state keeps counting even from a different session. The `<repo-hash>.<session-id>` filename is a write-side key only, so parallel sessions can't clobber each other's markers. See [`docs/hooks.md`](docs/hooks.md) (`require-code-review.sh`) and [`docs/design-decisions/content-addressed-review-markers.md`](docs/design-decisions/content-addressed-review-markers.md).
- **Compaction-aware marker re-injection** — `session-marker-dashboard.sh` matches `startup|clear|compact|resume`, restoring active-bypass marker visibility after auto-compact fires. See [Context management](#context-management).
- **Post-compaction authorization boundary restatement** — `restore-authorization-boundary-on-compact.sh` matches `compact` only, re-injecting the irreversible-action confirmation boundary the harness-generated compact summary's "Optional Next Step" section carries no trace of. The `authorization_boundary_restore` key in `<config-dir>/claude-config.toml` is its opt-out and silences only the boundary text, so the shipping statement is still emitted; see [`docs/hooks.md`](docs/hooks.md). See [Context management](#context-management).
- **Post-compaction state block** — `restore-session-state-on-compact.sh` matches `compact` only, re-injecting the skills loaded this session with their SKILL.md paths, the branch's plan file, and the newest quoted prompts, after every manual and automatic compaction. It does not steer the summary itself. See [Context management](#context-management) and [`docs/hooks.md`](docs/hooks.md) for what it omits and its limits.
- **Compaction summary steering** — `steer-compaction-summary.sh` is a `PreCompact` hook that prints a constant instruction text, asking the compaction summary, automatic or manual, to end with a `Continuity` section: goal, status, task list, next step, pending engineer authorization and open questions, under attribution rules for quoted and untrusted text. It is advisory model behavior, not a guarantee. Its next-step heading tells the resuming agent it may take a reversible step without asking. `docs/hooks.md`'s entry for `steer-compaction-summary.sh` gives where that step may come from, what the section does not authorize and the known limits. The only kill switch is the rollback in [`docs/hooks.md`](docs/hooks.md), which also gives the recovery when automatic compaction ends in "Autocompact is thrashing" and the registration names a missing hook file. See [Context management](#context-management).
- **Read-before-dispatch routing gate** — `require-routing-read.sh` blocks subagent spawn during `/plan-review` until `ROUTING.md` is read; a PostToolUse companion records the read per session. See [`docs/hooks.md`](docs/hooks.md).
- **Self-consuming continuity files** — `/handoff`/`/brief` write to a durable `~/.claude/` directory, not `/tmp`, so they survive a reboot. Three paths consume the file: a `PostToolUse` `Read` hook mechanically consumes it the moment it's read directly (the backstop for a plain `Read` after `/clear`), `resume-context.sh` consumes it on the fresh-process path, and `/resume-context` consumes it through `resume-context.sh --consume-only` before reading it in the current session. Every consume also lands in a per-uid `/tmp` index a different session can query via `find-consumed-continuity-file.sh`, rather than grepping every moved file by content. Owner-only permissions come from `./install.sh`'s one-time hardening, not a per-skill chmod. See [`docs/hooks.md`](docs/hooks.md) (`consume-durable-continuity-file-on-read.sh`), [`docs/design-decisions.md`](docs/design-decisions.md), and [Context management](#context-management).
- **Post-crash session recovery** — `post-crash-sessions` cross-references five session-liveness sources, including a never-swept lookup corpus that survives a same-day crash with no reboot, to find and resume crash-orphaned sessions, with a versioned `--json` mode for programmatic consumers. See [`docs/scripts.md`](docs/scripts.md).
- **Project-layer composition by glob + Skill-tool dispatch** — `/plan-it`, `/plan-review`, `/code-review`, and `/test-conventions` glob for `.claude/skills/<parent>-<project>/SKILL.md` at runtime; consuming repos extend the base skill without forking. Description-based auto-trigger was empirically tested and rejected (it doesn't fire from inside a running skill). Add-on skills on the project side should set `disable-model-invocation: true` — the parent invokes them via the Skill tool, so their description doesn't need to be in the always-loaded skill-listing budget. See [docs/skills.md](docs/skills.md) and [`docs/design-decisions/project-layer-composition.md`](docs/design-decisions/project-layer-composition.md).
- **Three-tier redaction** — tracker-ID regex (always on in a gated repo), opt-in user-local blocklist, reviewer discipline for structural fingerprints and private-corpus provenance. See [Private-project redaction](#private-project-redaction).
- **Multi-account transcript corpus scope** — `transcript-analysis.py`, `post-crash-sessions`, `analyze-context.py`, and `token-analyzer.py` default to the union of every root in `~/.claude/transcript-config-dirs`, except the subcommands that read the active account only. A subcommand that prints a resolved-scope header states the root count there. See `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file" for which subcommands those are and the per-subcommand mechanics.
- **Leaf-module decomposition over a monolithic CLI script** — corpus read, scope resolution, redaction, pricing, and rendering logic live in an importable package so other scripts can reuse it directly instead of exec-loading the CLI module. See [`docs/transcript-analysis-architecture.md`](docs/transcript-analysis-architecture.md).
- **Round-3-triggered architect consult, re-armed every three reviewed states by a content-free latch** — `require-architect-consult.sh` denies a reviewer-persona spawn once a branch's distinct `(HEAD sha, staged-diff sha256)` states hit a cap of two, interrupting a non-converging review loop before the round-3 fan-out it exists to prevent gets paid for. Each consult restarts the count, so the gate asks again after every three more reviewed states, `/ready-for-review` passes included. Unlike this repo's content-addressed markers described above (decision 2), the latch is presence-only and does not track state changes, since the diff changing is exactly what rounds 3+ look like. See [`docs/hooks.md`](docs/hooks.md) (`require-architect-consult.sh`, `log-reviewer-round.sh`), [`docs/design-decisions/round-cap-consult-rearm.md`](docs/design-decisions/round-cap-consult-rearm.md) for the re-arm interval and its reset, and `docs/design-decisions.md` §45.

## Quickstart

```bash
git clone git@github.com:cordova-strategy/workflow-gates.git ~/claude-config
cd ~/claude-config
./install.sh
```

This links the entries of `claude/.claude/` one by one into a real `$HOME/.claude/` directory. See "Updating after git pull" for what a later pull needs.

### Updating after git pull

Edits to existing files, and new files nested under a directory `~/.claude` already links into this checkout, are on disk after `git pull`. A running session may need a restart to read them.

`settings.json` is generated, so a change to `settings.base.json` takes effect at the next new bash or zsh shell, or the next `./install.sh` or `render-settings.sh` run, not on pull plus a restart of `claude`. [`docs/scripts.md`](docs/scripts.md)'s `ensure-settings-render.sh` entry lists the cases that never render, and a case it does not list, such as zsh with `ZDOTDIR` set or an IDE or desktop launch, may not render either.

A new entry directly under `claude/.claude/` and any new wrapper under `claude/.local/bin/` need `./install.sh`, because `~/.claude` and `~/.local/bin` are real directories.

What only the installer produces needs it too: the `~/.local/bin` copy of `relocate-claude-config`, plugin registrations, migrations, the stow package list in `claude/.claude/scripts/stow-packages.sh`, and any change to `install.sh` itself.

To check a new file, run `ls "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/<path under claude/.claude/>"`, which assumes no same-named local file of yours sits there. "No such file or directory" means re-run the installer once the change is in the checkout.

If you installed the Cursor adapter, run `python3 ~/.claude/scripts/cursor-adapter/cursor-adapter.py check` after a pull: it compares the entries in `~/.cursor/hooks.json` with what the checkout now generates. An added, changed or removed registration, or a changed tool map or contract version, is reported with its fix: quit Cursor, re-run `install` with the arguments [`docs/cursor-adapter.md`](docs/cursor-adapter.md) § "Commands" gives, and relaunch.

## Requirements

- **Operating system:** Linux, macOS, or WSL2. Native Windows (PowerShell / cmd.exe) is not supported — every hook is a bash script and `install.sh` uses GNU `stow` with symlinks. If you're on Windows, install inside [WSL](https://learn.microsoft.com/en-us/windows/wsl/install) instead.
- **Shell:** bash 5.2 or newer, first on the PATH Claude Code starts with. Every hook, script, and `install.sh` uses `#!/usr/bin/env bash`. On macOS, `/bin/bash` is 3.2, so run `brew install bash` and put Homebrew's bin directory before `/bin` on PATH. Elsewhere, install bash 5.2 or newer by any means that puts it first on PATH: a distro package, Homebrew on Linux, or a source build. Below the floor, `install.sh` exits naming the bash it found, and every gate denies with "could not source _lib.sh"; `docs/hooks.md` § "Bash version" describes the rest. CI runs bash 5.2.
- **Tools:** `stow`, `git`, `gh`, `jq`, `sha256sum`, `python3`, and the `claude` CLI. `install.sh` verifies they exist and exits early if any are missing.
- **`git` version:** git 2.43 or newer, first on the PATH Claude Code starts with. 2.43 is the git Ubuntu 24.04 ships, and the floor follows that release, not the oldest git the code runs on. Debian 12 (git 2.39.5) and Ubuntu 22.04 (git 2.34.1) ship an older git; `brew install git` (Homebrew on macOS or Linux) or any other package that puts git 2.43 or newer first on PATH meets the floor. `install.sh` exits before changing anything when `git --version` reports a lower version or none it can read. Nothing checks the version at runtime, so a `git pull` does not re-check it; re-run `./install.sh` from the shell that launches Claude Code to check.
- **`jq` version:** `review-pr-checkout.sh`'s stacked-base audit needs a `jq` whose `jq -R -s` keeps NUL bytes in raw input. That behavior was verified on jq 1.8.2 only. A `jq` that truncates raw input at NUL makes every stacked PR with a non-empty delta exit 2 there.
- **`timeout` version:** `timeout` (or `gtimeout`) must accept `-k` (GNU coreutils, or BusyBox 1.35.0 or newer; other implementations are unverified), because a `timeout` that rejects `-k` makes every gate hook deny its tool calls, as `docs/hooks.md` § "Gate deadlock recovery" describes. The Cursor adapter is stricter and needs GNU coreutils' `timeout` or `gtimeout`; `docs/cursor-adapter.md` § "Prerequisites" gives the reason.
- **Python:** `python3` 3.14 or newer, first on the PATH Claude Code starts with. Install it through Homebrew, or through pyenv with `pyenv install` and then `pyenv global`. The floor is the one minor CI tests, the `python-version` pin in `.github/workflows/tests.yml`. `install.sh` exits before changing anything when `python3` reports a lower version or none it can read. At session start and resume, `check-python-floor.sh` warns when the hooks' `python3` is missing, reports no version, does not answer within 2 seconds, or is below the floor. It cannot stop the session.
  - A version-manager shim resolves `python3` per directory, and a project's own `.python-version` overrides `pyenv global` there, so claude-config's hooks are expected to run under the `python3` that project's pin resolves to. That expectation is unverified.
  - `install.sh` checks only the directory it runs in, so for a project pinned below the floor, raise or remove that project's pin.
  - `docs/hooks.md` § "Python version" covers headless runs, per-project version pins and the rest.
- **Optional:** `pytest` for running the test suite (see the Tests section below for the command; add `-n0` to run serially for `-s` / `--pdb` / `-x` debugging).
- **Claude Code CLI:** 2.1.295 or newer, because every gate registration sets `onFailure: "block"`, which older versions may ignore or reject (unverified). `install.sh` warns when the `claude` on its PATH reports an older version, or when it cannot read a version from `claude --version`. It does not run on `git pull`, so update Claude Code before pulling. If you pulled first, update Claude Code, restart it, and confirm `/hooks` lists the gates and `/permissions` shows the deny rules.

**macOS:** `bash` 5.2 or newer and `sha256sum` come from Homebrew. `sha256sum` ships in GNU `coreutils`. Install with `brew install bash coreutils`, put Homebrew's bin directory before `/bin` on PATH (`export PATH="$(brew --prefix)/bin:$PATH"`), then add the gnubin directory to PATH so the unprefixed `sha256sum` resolves: `export PATH="$(brew --prefix coreutils)/libexec/gnubin:$PATH"`.

**PATH setup for script wrappers:** The user-facing scripts are installed as wrappers under `~/.local/bin/`. That directory needs to be on your PATH:

- **bash / zsh (any platform):** `install.sh` adds `export PATH="$HOME/.local/bin:$PATH"` to `~/.bashrc` and `~/.zshrc` itself, idempotently, on every run. If either file is a symlink (e.g. into another dotfiles-management repo), `install.sh` won't write through it — it either finds a `.local`-suffixed companion file that rc file already sources and manages the PATH block there instead, or prints a warning telling you the exact line to add and where. Restart your shell (or `source ~/.zshrc` / `source ~/.bashrc`) after the first run.
- **fish (any platform):** not automated. Add once: `fish_add_path ~/.local/bin`
- **Settings render block:** `install.sh` also appends a second marked block, between `# BEGIN claude-config: ensure settings.json render` and `# END claude-config: ensure settings.json render`, to the same files. It runs `ensure-settings-render.sh` in every new shell that reads them, which re-renders `settings.json`. Deleting those two lines and everything between them removes it until the next `./install.sh` run re-adds it. [`docs/scripts.md`](docs/scripts.md)'s `ensure-settings-render.sh` entry covers which non-interactive shells run it.

Verify: `command -v cleanup-merged-branches` should print the wrapper path.

**Existing users:** `git pull` does not apply the owner-only permissions on `~/.claude` and `~/.claude.json`; only `./install.sh` does. "Updating after git pull" above says when new wrappers need it too. Re-run it once to apply the permissions. After re-stowing, run `git status` in the repo: if any file under `claude/.local/bin/` shows as modified, stow's `--adopt` flag adopted a same-named local file. Revert with `git checkout claude/.local/bin/<name>` and rename the conflicting local script.

`settings.json` is generated from `settings.base.json` by `render-settings.sh`. [`docs/scripts.md`](docs/scripts.md) describes the render and the shell-startup repair, and [`docs/auto-mode.md`](docs/auto-mode.md#what-to-put-in-settingsoverlayjson) states which keys the optional `settings.overlay.json` owns. A machine that still has the tracked `claude/.claude/settings.json`, including a dirty copy that blocks `git pull`, follows the Migration steps in [`CHANGELOG.md`](CHANGELOG.md) before pulling. A blocked pull cannot deliver them, so read them first with `git fetch origin && git show origin/main:CHANGELOG.md`.

`install.sh` renders only the default `~/.claude` profile; [`docs/security-hardening.md`](docs/security-hardening.md#limitations) covers any other profile.

Before pulling a change that raises the bash or Claude Code floor, update both from a terminal, restart any running Claude Code session, and pull from a separate terminal. `docs/hooks.md` § "Gate deadlock recovery" gives the full procedure, including what to do if gates deny after a pull.

## What this installs

```
claude/        # stow package — claude/.claude/ → ~/.claude/
claude-skills/ # stow package — claude-skills/skills/ → ~/.claude/skills/
plugins/       # marketplace plugins (see Plugins section below)
docs/          # design-decisions, walkthrough, hooks, skills, scripts, auto-mode, redaction
.github/       # workflows, dependabot
.claude/       # repo-local plans, settings, worktrees (gitignored)
```

### Workflow

The skills form a sequential pipeline that covers the full contribution lifecycle. Hooks enforce the transitions so steps cannot be skipped.

Linear pipeline: plan-it → plan-review → code → code-review → commit → ready-for-review → push → respond-pr; each transition gated by a require-\* hook.

```mermaid
flowchart LR
    A[/plan-it/] --> B[/plan-review/]
    B -->|"require-plan-review.sh\ngates ExitPlanMode + Write/Edit while plan exists\n(exempt: writes to the plan file itself)"| EPM([ExitPlanMode / present to user])
    EPM --> C([Write code])
    C --> D[/code-review/]
    D -->|"require-code-review.sh\ngates git commit"| E([git commit])
    E --> F[/ready-for-review/]
    F -->|"require-ready-for-review.sh\ngates git push"| G([git push / PR open])
    G --> H([Review comments arrive])
    H --> I[/respond-pr/]
    I -->|"require-respond-pr.sh\ngates gh api comment reads/posts"| J([PR replies posted])

    K([Session start]) -->|"capture-session-id.sh\nwrites session-id for marker lookup"| D
    K --> F
```

**Skills in the pipeline:**

- **`/plan-it`** — produce the implementation plan.
- **`/plan-review`** — review the plan against domain checklists.
- **`/code-review`** — principal-engineer review with ripple-effect triage.
- **`/skill-review`** — behavioral-equivalence audit when a `SKILL.md` changes. **Hook-enforced.** See [docs/skills.md](docs/skills.md#project-scoped-plugins).
- **`/agent-review`** — same audit for agent files (`claude/.claude/agents/*.md` or `plugins/*/agents/*.md`). Dispatcher-invoked by `/code-review`; **not** hook-enforced. See [docs/skills.md — Skill architecture notes](docs/skills.md#skill-architecture-notes).
- **`/ready-for-review`** — final tests + cumulative-diff review before push.
- **`/pr-description`** — author a PR body to standard, or verify an existing one against branch state.
- **`/respond-pr`** — fetch and reply to all PR comments with `[Claude Code]` attribution.

**Hook transitions:**

| Hook | Gates | Cleared by |
|---|---|---|
| `require-plan-review.sh` | `Write`/`Edit`/`ExitPlanMode` while an uncommitted or modified plan file exists in `.claude/plans/`, except a `Write`/`Edit`/`MultiEdit` targeting one of those plan files itself | `/plan-review` marker covering the current plan set |
| `require-code-review.sh` | `git commit` — see [`docs/hooks.md`](docs/hooks.md)'s `require-code-review.sh` bullet for the exact trigger | `/code-review` run against current staged state |
| `require-skill-review.sh` | `git commit` — see [`docs/hooks.md`](docs/hooks.md)'s `require-skill-review.sh` bullet for the exact (base-relative) trigger | structural validation + `/skill-review` behavioral-equivalence audit |
| `require-plugin-version-bump.sh` | `git commit` under a plugin dir without a version bump on the branch (see [Plugins](#plugins-marketplace)) | bump the plugin's `version` field |
| `deny-private-project-refs.sh` | `git commit`, `gh pr create`, `gh pr edit`, `gh issue create`, `gh issue comment`, `gh issue edit`, mutating `gh api` — see [`docs/hooks.md`](docs/hooks.md)'s `deny-private-project-refs.sh` bullet for the exact `git commit` trigger | Clean the flagged tracker ID or private-project name from the diff/PR/issue body |
| `deny-pii-in-commits.sh` | `git commit` when PII/PHI is in the staged diff or commit message (opt-in), or a credential-shaped value is (always on) — see [`docs/hooks.md`](docs/hooks.md)'s `deny-pii-in-commits.sh` bullet for the exact trigger | Remove the flagged content; see [`docs/hooks.md`](docs/hooks.md) |
| `deny-data-file-reads.sh` | `Read` of a data-shaped file (opt-in) | No clear — inspect data files outside Claude |
| `deny-credential-bash-reads.sh` | `Bash` command referencing a credential-shaped path (SSH key, `.netrc`, cloud credential store, and similar) | No clear — no bypass valve; inspect/run the specific command outside Claude |
| `deny-credential-file-reads.sh` | `Read` of a credential-shaped path, including through a symlink | No clear — no bypass valve; inspect the file outside Claude |
| `deny-network-installs.sh` | `Bash` command that installs a named package (including `uv add`), uses `npx`/`bunx`/`uvx`/`pipx run`/`npm exec` with an explicit `-y`/`--yes`, uses `pnpm`/`yarn dlx` unconditionally, or hands fetched content to a shell/interpreter | No clear — no bypass valve; ask the user to run the specific command in a separate terminal |
| `ask-new-dependency-disclosure.sh` | — (PreToolUse `Edit`/`Write`/`MultiEdit` to `package.json`, informational) | Asks, naming each `name@constraint` pair, when the edit adds a dependency not already declared; see [`docs/security-hardening.md`](docs/security-hardening.md) |
| `redact-credential-values.sh` | — (PostToolUse `Bash`/`Read`/`WebFetch`/`Grep`/`Task`, informational) | Redacts a credential-shaped value in the tool result via `updatedToolOutput`; see [`docs/hooks.md`](docs/hooks.md) |
| `deny-reviewer-tree-mutation.sh` | `Bash`/`Write`/`Edit`/`MultiEdit` from a review-only agent (`ciso-reviewer`, `staff-*`, `Explore`, `Plan`) that would mutate the tree under review | No clear — confirm by reading and tracing; a persona's scratch work follows its `## Scratch execution` section |
| `deny-plan-writer-off-plan-writes.sh` | `Write`/`MultiEdit`, or an `Edit` to anything but an existing `.claude/plans/` file, from a plan-writer agent (`plan-architect`) | No clear — the agent returns its sections as text |
| `require-architect-consult.sh` | Reviewer-persona `Agent`/`Task` spawn when a branch is entering its third distinct reviewed state, and again after each three more since its last consult | A `plan-architect MODE=consult` dispatch (recorded as a per-branch latch that restarts the count), or the `round_consult_gate` config key set to `false` |
| `require-diff-size-prompt.sh` | `git commit` that brings the branch's diff to 400 or more changed lines outside `.claude/plans/`; any commit made while a merge, rebase, cherry-pick or revert is paused, a `--continue` form included, is allowed unmeasured | The engineer's `Proceed anyway` answer, recorded by `~/.claude/scripts/diff-size-ack.sh` as a per-branch latch |
| `deny-no-op-dispatch.sh` | `Agent`/`Task` spawn whose prompt is under 600 characters and matches a closed no-work idiom list | No clear — state the dispatch's actual work in the prompt, or end the turn without a tool call |
| `require-ready-for-review.sh` | `git push`, `gh pr ready`, `gh pr create` | `/ready-for-review` run since last commit |
| `deny-default-branch-push.sh` | `Bash` push whose destination is a protected branch or cannot be resolved, and a mutating `gh api` call to a ref-moving endpoint | No clear — push a feature branch and open a PR, or ask the engineer to run the push with the `!` prefix. Best-effort command-text parsing: the hook header lists the Known gaps and the accepted over-denials, `docs/hooks.md` covers how to react to the over-denials, and `docs/security-hardening.md` covers the required server-side branch protection |
| `require-respond-pr.sh` | `gh api` PR comment reads/posts | `/respond-pr` active bypass marker |
| `advance-past-commit-stall.sh` | — (Stop, `turn-gate`) | Forces the turn to continue past a commit/push/PR-open permission question; see [Autonomous shipping](#autonomous-shipping) |
| `send-back-skipped-self-review.sh` | — (PreToolUse `SubagentHandback` + SubagentStop, `turn-gate`) | Sends a `code-writer` subagent back once when its return lacks reviewer-file Reads, a ledger line or a diff re-read; see [`docs/hooks.md`](docs/hooks.md) |
| `capture-session-id.sh` | — (SessionStart, no gate) | Writes session-id so marker filenames are per-session |
| `nudge-handoff-near-context-cap.sh` | — (PostToolBatch + Stop, advisory) | Injects a one-shot reminder near the context cap; see [`docs/handoff-nudge.md`](docs/handoff-nudge.md) |
| `nudge-error-mode-analysis.sh` | — (UserPromptSubmit, advisory, opt-in) | Injects a one-shot suggestion to run `/error-mode-analysis`; see [`docs/error-mode-nudge.md`](docs/error-mode-nudge.md) |
| `nudge-memory-store-audit.sh` | — (SessionStart, advisory) | Nudges an audit of the machine's auto-memory stores once their total size passes a count-scaled threshold; see [docs/memory-audit-nudge.md](docs/memory-audit-nudge.md) |
| `nudge-worktree-anchor.sh` | — (UserPromptSubmit, advisory) | Reports when the session is working from the main tree of a worktree-enforcing repo while a linked worktree other than a `review-pr` checkout exists |
| `check-branch-divergence.sh` | — (SessionStart, advisory) | Surfaces feature-branch divergence from `origin/<default>`; see [`docs/hooks.md`](docs/hooks.md) |
| `set-session-title-from-branch.sh` | — (SessionStart, advisory) | Sets the terminal tab title to `<repo>/<branch>` on feature branches; see [`docs/hooks.md`](docs/hooks.md) |
| `bootstrap-project-plugins.sh` | — (SessionStart, informational, on by default) | Installs a trusted repo's missing `enabledPlugins` into the plugin registry at `-s local` in the background; `plugin_bootstrap = false` turns it off; see [`docs/hooks.md`](docs/hooks.md) |
| `track-permission-prompts.sh` | — (Notification, `informational`, opt-in) | Appends a redacted permission-prompt event to a local log; see [Permission-prompt tracking](#permission-prompt-tracking) |

See [`docs/walkthrough.md`](docs/walkthrough.md) for a concrete example of one full contribution cycle with hooks firing. For full descriptions of all hooks, skills, scripts, and project-scoped plugins, see [`docs/hooks.md`](docs/hooks.md), [`docs/skills.md`](docs/skills.md), and [`docs/scripts.md`](docs/scripts.md).

### Statusline

```
Opus 4.7 [###-------] 32% • 5h:7% • 7d:24% • $1.24 • ~/MyCode/proj • (main)
```

`statusline-command.sh` renders model, context usage percentage, 5-hour and 7-day capacity used percentages (for subscription plans), session cost (for API-based plans), working directory, git branch, and a clickable link to the current branch's open PR (colored by review state) in the status bar. Configured in `settings.base.json` via the `statusLine` key, which the render owns, so an edit to it in `settings.json` is reverted.

The account segment (email / plan) reads `${CLAUDE_CONFIG_DIR:-$HOME}/.claude.json`, so it follows whichever account the running session authenticated as. `CLAUDE_CONFIG_DIR` is a first-party Claude Code env var that relocates `~/.claude` paths (see the [`.claude` directory reference](https://code.claude.com/docs/en/claude-directory)) — any account-switching setup that sets it before launching Claude Code gets a matching statusline for free.

### Plugins (marketplace)

Skills that apply to one or a few private projects — not broadly to all sessions — live as marketplace plugins under `plugins/<name>/` rather than in `claude-skills/skills/`. This keeps them out of the global skill catalog and lets them be installed only in the repos that need them.

This repo exposes a marketplace via `.claude-plugin/marketplace.json`. Each plugin lives under `plugins/<name>/` with a `.claude-plugin/plugin.json` manifest and skills under `plugins/<name>/skills/<name>/SKILL.md`.

**Current plugins:**

`./install.sh` registers the `claude-config` marketplace automatically, and — when run from within claude-config's own checkout — also installs, at project scope, whichever of this repo's own plugins its committed `.claude/settings.json` declares enabled. To register the marketplace manually (without running `install.sh`), run `claude plugin marketplace add <path-to-claude-config>`. Then install any of the plugins below at project scope in a consumer repo:

Marketplace registration and user-scope `enabledPlugins` install are also available standalone via `register-marketplace` — `install.sh` calls it once for its own profile, but a machine running multiple Claude Code config profiles (each pointed at its own config directory via `CLAUDE_CONFIG_DIR`) can re-run it per profile: `CLAUDE_CONFIG_DIR=<profile-dir> register-marketplace`. See [`docs/scripts.md`](docs/scripts.md) for the full description.

`skill-management`, `plugin-semver`, `npm-semver` and `lovable-cloud` ship gates that need the bash and Claude Code versions in [Requirements](#requirements). Each plugin takes a raised floor on `claude plugin install` or `claude plugin update`, so raise bash and Claude Code before installing or updating it. Below the bash floor, each gate denies every call its registration covers, not only the guarded action: every `Bash` call for `skill-management`, every `Write` call for `lovable-cloud`, and only `git commit` calls for `plugin-semver` and `npm-semver`. Below the Claude Code minimum, how that version treats the `onFailure` field is unverified, so a gate that crashes or times out may not block.

- **`lovable-cloud`** — Skills for Lovable Cloud projects: Project/Workspace Knowledge fields, edge-function auth model (ES256 gateway constraint, two-tier auth), and migration-sync workflow. `claude plugin install lovable-cloud@claude-config --scope project`
- **`skill-management`** — Authoring guardrails for SKILL.md files: a commit-time structural validator (catches frontmatter that would silently truncate from the harness's skill listing or fail strict-YAML parsing) plus a behavioral-equivalence audit via `/skill-review`. `claude plugin install skill-management@claude-config --scope project`

  **Plugin dependency:** the structural validator imports `pyyaml`. On first session in a consumer repo, the plugin's `SessionStart` hook provisions a persistent venv at `${CLAUDE_PLUGIN_DATA}/venv` and installs `pyyaml` into it; the commit-time hook prefers that venv's `python` and falls back to system `python3`. `./install.sh` does not install anything into the host Python — contributors who run the test suite set up a repo-local `.venv` per [Tests](#tests).

- **`claude-hook-review`** — Review playbook for `.claude/hooks/*.sh` and `settings.json` hook entries: event/matcher selection, path resolution, script skeleton, fail-open/fail-closed posture, dispatch drift, and the review checklist. `claude plugin install claude-hook-review@claude-config --scope project`
- **`plugin-semver`** — Semver and version-field discipline for Claude Code plugin changes: when to bump major/minor/patch, which fields must be kept in sync, and a commit-time hook (`require-plugin-version-bump.sh`) that blocks a plugin-directory change unless the plugin's version was raised on the branch. `claude plugin install plugin-semver@claude-config --scope project`
- **`npm-semver`** — Semver and version-field discipline for published npm packages: when to bump major/minor/patch against the package's declared public API, a reminder to propagate a bump to consuming repos, and a commit-time hook (`require-npm-version-bump.sh`) that blocks a non-private package's source change unless `package.json`'s version was raised on the branch. `claude plugin install npm-semver@claude-config --scope project`
- **`linear-formatting`** — Linear issue-comment and issue-link formatting conventions for tracker writes: issue-ID auto-linking and comment markdown support. Names each MCP tool by role across both observed server prefixes rather than picking one. Distinct from the unrelated `linear@claude-plugins-official` plugin, which only registers the Linear MCP server and carries no skills. `claude plugin install linear-formatting@claude-config --scope project`
- **`issue-triage`** — Stateless, report-only triage of a repo's open GitHub issues via `/issue-triage`: batched parallel evidence-gathering, cross-batch synthesis, and an independent claim-verification pass, delivered as a disposition report written outside the repository. All three dispatch stages run `general-purpose` under the operator's own ambient `gh` credentials and unrestricted `Bash`, with no command-level enforcement. The same prompt-level standing rules (never invoke a `gh` write subcommand, never target a repo other than the run's resolved target) are the only control, applied identically to all three. Install only where the credential's actual reach, the untrusted issue/comment input, and the unredacted artifact retention are all acceptable. `claude plugin install issue-triage@claude-config --scope project`

### Agents

Two agent types ship in `claude/.claude/agents/`:

**Reviewer subagents** — eight stack-agnostic personas spawned by `/plan-review` and `/code-review` based on the **Item ownership** tables in those skills. Each runs in its own context with tools `Read`, `Grep`, `Glob`, `Bash`, `Write`; all write structured findings to `agent-reviews/<agent-name>-<epoch>-<slug>.md` when dispatched with `findings_path:` and return only a pointer line inline.

- **`ciso-reviewer`** — threat modeling, auth boundaries, privilege escalation, data exposure, defense in depth.
- **`staff-backend-engineer`** — API contracts, error handling, idempotency, retry semantics, service boundaries; AND application data-store schema design (relational + NoSQL): partition keys, GSI/LSI, document shape, single-table vs multi-table, index coverage for app queries.
- **`staff-frontend-engineer`** — components, state, data fetching, cache consistency, routing, forms, accessibility, Web Vitals, i18n, client-side analytics emission.
- **`staff-data-engineer`** — operational data infrastructure across all stores: migration pipeline impact, DDL execution shape, CDC / change-stream config, ETL/ELT pipelines, warehouse ingestion transport, schema-drift detection, catalog / lineage tracking.
- **`staff-analytics-engineer`** — warehouse-side modeling (fact/dim, SCD, partitioning, materialization), transformation correctness, source-schema review for ELT-readiness from a data-contract consumer perspective.
- **`staff-platform-engineer`** — CI/CD, IaC, shell, deployment ordering, secret provisioning; observability coverage, alerting, SLO impact, runbook linkage, load, cost; deploy-window ordering and lock-budget on migrations.
- **`staff-product-engineer`** — spec-to-user-problem fidelity, critical spec reading, telemetry semantics, adjacent-regression, backward compat, accessibility-as-spec-fidelity.
- **`staff-sdet`** — testability of the design, pyramid shape, edge cases, mock design, fixture realism, security-invariant coverage, production code that lacks tests.

Schema-change diffs nominally route three ways — `staff-backend-engineer` (designs), `staff-data-engineer` (operational / pipeline impact, DDL shape), `staff-analytics-engineer` (ELT-readiness). Trigger discipline in the skill bodies prevents three-persona fire on trivial additive changes. The decision criteria for adding, splitting, or excluding a persona — including why DBRE, data platform engineer, and data steward are deliberately not in the roster — are in [docs/design-decisions/specialist-reviewer-roster.md](docs/design-decisions/specialist-reviewer-roster.md).

For guidance on extending, splitting, or spawning personas, see [design-decisions/reviewer-persona-roster-operations.md](docs/design-decisions/reviewer-persona-roster-operations.md).

**`skill-fidelity-reviewer`** — a reviewer spawned by `/ready-for-review` (not by the two dispatchers, so it is outside the specialist-roster count above). It checks whether the skills a branch's work invoked were actually executed or silently abbreviated: it reads each invoked skill's body fresh and compares it to the delivered diff, so the observer never shares the deviating session's reasoning. Tools `Read`, `Grep`, `Glob`, `Write` — no `Bash`, because its task is closed-form (it is handed the skill-invocation list, not raw transcripts). Like the specialist reviewers, it writes findings to `agent-reviews/<agent-name>-<epoch>-<slug>.md` under `findings_path:` and returns only a pointer line.

**`comment-discipline-reviewer`** — a reviewer spawned by `/code-review`'s Ripple-effect-triage Change-type table (also outside the specialist-roster count above), for diffs that add or modify a comment or durable in-repo doc prose beyond a hygiene tweak. It checks the diff against the CLAUDE.md prose rules its agent file names from a context the authoring session never touched, enumerating every violating site rather than the one a human happened to point at. `/plan-review` also spawns it on every round to review the plan's own prose before approval. Tools `Read`, `Grep`, `Glob`, `Write` — no `Bash`, same closed-form rationale as `skill-fidelity-reviewer`: the task is reading a diff or a plan file against a fixed rule set, not shelling out. Like the specialist reviewers, it writes findings to `agent-reviews/<agent-name>-<epoch>-<slug>.md` under `findings_path:` and returns only a pointer line.

**`code-writer`** — a non-reviewer Sonnet agent that implements delegated code changes and self-reviews its own diff before returning, verifying it against the relevant `staff-*` reviewer angles so review-finding-class defects are caught in its own context rather than as a parent round-trip. Dispatched by the parent in place of `general-purpose` for code-writing; see `claude/.claude/CLAUDE.md` "Model Routing" and `docs/design-decisions.md` §11.

### Configuration files

- **`CLAUDE.md`** — baseline engineering instructions (judgment heuristics, working style, safety rules).
- **`.claude/rules/`** — path-scoped instructions, loaded automatically only when a matching file is opened; used here for skill/agent self-review discipline, per-file-type review-pipeline dispatch, test-tree packaging, this repo's bash unit-test-seam mechanics, the shell floor, and Cursor adapter parity.
- **`claude/.claude/rules/`** — the stowed, user-scope sibling (installs to `~/.claude/rules/`); holds CI/infra, SQL/DDL, Python environment, Go, settings.json conventions, and CLAUDE.md/AGENTS.md loading conventions that apply across every repo the user opens, not just this one.
- **`settings.base.json`** — global settings wiring up the hooks, statusline, and a `permissions.deny` hard floor for `sudo`, secret-file reads, and tool-availability entries (see [Auto mode](#auto-mode)).
  - `settings.json` — the file Claude Code actually reads — is generated, so a hand edit to a key that base or the overlay owns is reverted at the next render, while other keys carry forward. `render-settings.sh` merges `settings.base.json` with an optional, untracked `settings.overlay.json`, and `install.sh` runs it; see [`docs/scripts.md`](docs/scripts.md) for the render and [`docs/auto-mode.md`](docs/auto-mode.md#what-to-put-in-settingsoverlayjson) for the overlay contract and which keys carry forward.
  - Ships no repo-chosen default `model`, `theme`, or `tui`. The escalation path for Opus judgment is `plan-architect`, dispatched automatically by `/plan-it` Step 5 or on the user's explicit ask for an ad hoc consult (Model & Effort Routing section of `CLAUDE.md`).
  - `ANTHROPIC_MODEL`/`CLAUDE_CODE_EFFORT_LEVEL`, exported from your shell profile, are honored by Claude Code directly and need no `settings.json` write at all — the machine-wide alternative to `/config`/`/effort` (see [Machine-specific overrides](#machine-specific-overrides)).

### Scripts

Utility scripts in `claude/.claude/scripts/` (stowed to `~/.claude/scripts/`); user-facing ones are installed as wrappers under `~/.local/bin/`. For full descriptions of every script, see [`docs/scripts.md`](docs/scripts.md).

## Configuration

Configuration options spanning machine-local, project-local, and user-local settings. See [SECURITY.md](./SECURITY.md) for the threat model — what the hook system protects against and what it doesn't.

### Worktree enforcement

`require-worktree-for-git-writes.sh` denies a non-read-only git operation (`commit`, `push`, `rebase`, `reset`, `merge`, `checkout`, etc.) whose working directory it reads as the main working tree. Read-only git commands (`status`, `log`, `diff`, `fetch`, `show`, `blame`, etc.) are allowed. The hook reads a write's directory only from the session's working directory, `git -C`, and a `cd` that is the first word of a part of the command, where `;`, `&&`, `||`, `|` and `&` separate parts and a line break does not. A git write the command sends to another tree in any other way is judged in the directory the hook read, so from a linked worktree it can reach the main working tree. Examples include a `cd` after `then` or `do`, `pushd`, and `--git-dir` or `--work-tree`. A git write is not checked at all when its part begins with `cd` or holds an earlier git command. The hook applies only when the session's working directory is in a repo where enforcement is on. `require-worktree-for-file-writes.sh` denies an `Edit`, `Write` or `MultiEdit` to a file in the main working tree of a repo where enforcement is on. It exempts a path under `~/.claude/` or `$CLAUDE_CONFIG_DIR` that has no `..` segment, because the harness and skills write their own files there. Each hook's header lists its other known gaps under Known gaps.

Enforcement is opt-in per repo, with a committed `.claude/worktree-required` sentinel, or per machine, with the `worktree_required` config key. The key is checked together with the legacy `~/.claude/worktree-required` location, so a value set there before `CLAUDE_CONFIG_DIR` adoption still turns enforcement on. [`docs/config-file.md`](docs/config-file.md) describes both.

The race it prevents: concurrent Claude Code sessions sharing a working tree can step on each other — one session's `git reset --hard`, `git stash`, or `git checkout` silently wipes another session's uncommitted edits. See [Claude Code issue #34327](https://github.com/anthropics/claude-code/issues/34327) for examples of this failure mode in the wild.

Worktrees only isolate each session's state if each session gets its own — two sessions that independently anchor into the *same* linked worktree are back to that same race. Both hooks close that gap too. The first write into an unlocked linked worktree locks it for the writer, using the worktree's own git lock, so `git worktree unlock` clears it. While the pid that lock names is running, the hooks deny a write they read as going into that worktree from a caller that does not hold the lock, and the deny names that pid. Once the pid is no longer running, the next such caller takes the lock over within its own hook call, with no `git worktree unlock` step and no retry. [`docs/design-decisions/auto-clear-dead-pid-worktree-lock.md`](docs/design-decisions/auto-clear-dead-pid-worktree-lock.md) explains that takeover. If the takeover fails, the deny says whether to run `git worktree unlock` or to ask the engineer.

Claude Code writes its own lock on the worktree it creates for an `isolation: worktree` subagent. The hooks read that lock as held by the Claude Code process whose pid it names, and never clear it. Once that pid is no longer running, a write there is denied with a message that names the worktree and tells the agent to ask the engineer and not to unlock it itself. Once no agent is still working in that worktree, the engineer clears the lock with `git worktree unlock <path>`. A lock reason Claude Code writes in any other shape gets the deny for a lock reason the hooks cannot read. `_lib_worktree_lock_is_mine` in `claude/.claude/hooks/_lib.sh` states who holds a lock. The Known gaps in `_lib_worktree_collision_guard`'s header in that file, and in `require-worktree-for-git-writes.sh`'s header, list the accepted gaps.

#### Activating enforcement on a repo

The sentinel coexists with any existing `.claude/` content — `mkdir -p` is a no-op if the directory is already there, and the sentinel is an inert marker file alongside whatever project-level plans, `settings.local.json`, or untracked worktree dirs the repo already holds.

```bash
cd path/to/your/repo

mkdir -p .claude
cat > .claude/worktree-required <<'EOF'
# Claude Code worktree enforcement marker.
# Presence of this file activates ~/.claude/hooks/require-worktree-for-git-writes.sh.
# See https://github.com/cordova-strategy/workflow-gates for details.
EOF

grep -qxF '.claude/worktrees/' .gitignore 2>/dev/null || echo '.claude/worktrees/' >> .gitignore

git add .claude/worktree-required .gitignore
git commit -m "Activate Claude Code worktree enforcement"
```

#### Working inside a worktree

A [git worktree](https://git-scm.com/docs/git-worktree) is a linked working directory on a separate branch that shares the repo's `.git` object storage with the main clone. `git worktree add <path> -b <branch>` creates one; multiple worktrees of the same repo can have different branches checked out simultaneously, which is what lets concurrent Claude Code sessions stay isolated.

With enforcement active, start sessions for non-trivial work in a worktree instead of the main tree:

```bash
git worktree add .claude/worktrees/my-feature -b my-feature
cd .claude/worktrees/my-feature
# work happens here; git commit/push/etc. pass through the hook cleanly
```

The contributor `.venv` is gitignored and lives only in the main worktree root — linked worktrees never inherit it. See [Tests](#tests) for cross-worktree invocation.

Agent dispatches with `isolation: worktree` follow a separate rule, scoped to whether the agent's input or output touches the parent's working tree. See `claude/.claude/CLAUDE.md`'s Agent Briefing section for that rule. For PR-bound work that needs a meaningful branch name, create the worktree yourself first per the `branch-management` skill, then dispatch the agent into the new worktree.

To opt out, delete `.claude/worktree-required`.

#### Activate for all your repos (machine-level)

`./install.sh` now offers this interactively on every run — the snippet below is the non-interactive/scripted alternative, not the only path.

If you work across many repos and want enforcement everywhere without adding a marker to each, set the `worktree_required` config key:

```bash
~/.claude/scripts/config-set.sh worktree_required true
```

See [`docs/config-file.md`](docs/config-file.md) for the file's hand-edit contract. This activates enforcement for every git repo on your machine. Any repo that already has a committed `.claude/worktree-required` is unaffected (it was already enforcing). To exempt a specific repo from machine-level enforcement:

```bash
mkdir -p .claude && touch .claude/worktree-optout
```

The opt-out only modulates the machine-level default — it cannot exempt a repo whose committed `.claude/worktree-required` travels with the source.

Machine-level enforcement produces an untracked `.claude/worktrees/` directory in *every* repo you open, not just ones you've configured — so pair it with a global git-excludes entry rather than relying on each repo's own (possibly absent) `.gitignore`. This is a permanent, machine-wide change (it applies to every repo you ever open, not just this one); to reverse it later, remove the appended line from the same file:

```bash
f=$(git config --path --get core.excludesFile || echo "${XDG_CONFIG_HOME:-$HOME/.config}/git/ignore")
mkdir -p "$(dirname "$f")"
grep -qxF '**/.claude/worktrees/' "$f" 2>/dev/null || echo '**/.claude/worktrees/' >> "$f"
```

Without this, a `git add -A` in a repo that never got the per-repo `.gitignore` line (see above) can sweep live worktrees into a commit.

### Autonomous shipping

If the agent ends its turn asking whether you want to review the diff before it commits — even after finishing the work you asked for — the Shipping rule in `claude/.claude/CLAUDE.md` removes that pause. The agent commits, pushes the feature branch and opens the PR without pausing, and stops before merge. The diff-size gate, `require-diff-size-prompt.sh`, denies a large commit until you answer `Proceed anyway`; its row in the [Workflow](#workflow) hook table gives the threshold and what the count excludes. It is a cooperative-tier size prompt, not a security control (see its `cooperative` row in [`docs/hooks.md`](docs/hooks.md#threat-model-tiers)). It does not verify your answer. It allows the commit when it cannot measure the diff. Autonomous shipping applies to every stow consumer, in every repository.

`advance-past-commit-stall.sh` (a `Stop` hook) force-continues a permission-question stall in an eligible repo on a non-default branch. `restore-authorization-boundary-on-compact.sh` restates the shipping statement after compaction.

- `commit_stall_block = false` in `claude-config.toml` turns off the Stop hook for the config dir the session resolves (one per account). There is no per-repo exemption. It is not honored while `config-keys.psv` is unreadable or lacks its row; see [`docs/commit-stall-block.md`](docs/commit-stall-block.md).
- No setting turns off the CLAUDE.md rule. CLAUDE.md tells the agent that a hold you state in-session wins, and the Stop reason carves a stated hold out. Whether the agent honors a hold under the Stop hook is not measured; see [`docs/commit-stall-block.md`](docs/commit-stall-block.md).
- A session open during a `git pull` of this repo needs a restart to read an updated rule.
- See [`docs/security-hardening.md`](docs/security-hardening.md)'s "What unconditional autonomous shipping leaves unchecked" for what the remaining guards do not check, and [`docs/commit-stall-block.md`](docs/commit-stall-block.md) for the fire predicate, in-session recovery, log format and known limitations.

### PR cost disclosure

`pr-description` can embed the PR body's cost block — branch-scoped session count, token volume, and list-price dollars from `transcript-analysis.py cost --summary`. Off by default; gated by the `pr_cost_disclosure` config key, scoped to the Claude account, not to the repo.

```bash
~/.claude/scripts/config-set.sh pr_cost_disclosure dollars
```

The key resolves to exactly one config dir (`$CLAUDE_CONFIG_DIR` if set and absolute, else `$HOME/.claude`) and its value (`dollars` vs. anything else) toggles the mode account-wide, so one account's opt-in never activates disclosure under another — see [`docs/config-file.md`](docs/config-file.md) for the file format and resolution precedence.

The disclosed fields are not a safe-by-default aggregate — see the "The disclosed fields are not neutral" paragraph in [`docs/transcript-analysis.md`](docs/transcript-analysis.md)'s `cost` section and [`docs/hooks.md`](docs/hooks.md)'s "Non-hook opt-in/opt-out sentinels" for the full mechanics. `./install.sh`'s sentinel inventory (`report_sentinel_inventory`) reports this key's state alongside every other opt-in.

### Prose tightening pass

`pr-description` runs a `tighten-prose` pass over the drafted body before its checks. On by default, unlike PR cost disclosure above — opt out per account by setting the `pr_description_tighten_prose` config key to `false`, scoped the same way.

```bash
~/.claude/scripts/config-set.sh pr_description_tighten_prose false
```

See [`docs/hooks.md`](docs/hooks.md)'s "Prose tightening opt-out" for the full mechanics.

### Permission-prompt tracking

If you're running in `auto` permission mode and want to know which commands still trigger an interactive approval dialog — and how often — this opt-in hook captures it. `track-permission-prompts.sh` (a `Notification` hook, matcher `permission_prompt`) appends the redacted payload to a local, gitignored log whenever the `permission_prompt_tracking` config key resolves true for the config dir the session resolves.

```bash
~/.claude/scripts/config-set.sh permission_prompt_tracking true
```

See [`docs/permission-prompt-tracking.md`](docs/permission-prompt-tracking.md) for the log location/format, redaction coverage, and known limitations.

### Error-mode analysis nudge

`nudge-error-mode-analysis.sh` (a `UserPromptSubmit` hook) watches the current session's transcript for a repeated-failure pattern — hook denials, failed test runs, and user-correction phrases — and, once that composite crosses a threshold, suggests offering to run `/error-mode-analysis` if the current work looks close to delivered. It's off by default for every contributor.

`./install.sh` now offers this interactively on every run — the snippet below is the non-interactive/scripted alternative, not the only path.

```bash
~/.claude/scripts/config-set.sh error_mode_nudge true
```

See [`docs/error-mode-nudge.md`](docs/error-mode-nudge.md) for the fire predicate, log location, and known limitations.

### Cost ledger recording

`transcript-analysis.py cost-ledger --record` appends the current ISO week's cost and efficiency figures to a local ledger file outside this repo. The row aggregates every project's transcripts in scope, which by default includes every account declared in `~/.claude/transcript-config-dirs`. `--this-repo` narrows the project set. The row outlives Claude Code's rolling transcript cleanup. Off by default; a week not recorded while its transcripts are still on disk can't be recovered later.

`./install.sh` now offers this interactively on every run — the snippet below is the non-interactive/scripted alternative, not the only path.

```bash
~/.claude/scripts/config-set.sh cost_ledger_recording true
```

See [`docs/cost-ledger.md`](docs/cost-ledger.md) for the ledger's default location, schema, and recording mechanics, and [`docs/config-file.md`](docs/config-file.md) for the file's hand-edit contract.

### Repo relocation

Moving or renaming this checkout (`mv ~/current-location/claude-config ~/somewhere-else`) breaks every stow symlink under `~/.claude/` and `~/.local/bin/` at once — the symlinks stow created encode the checkout's location, and since `~/.claude/hooks/`, `~/.claude/skills/`, and the `~/.local/bin/*` wrappers are themselves part of what breaks, nothing is left running inside the checkout that could detect or explain the failure. Two guardrails address this:

1. **`deny-repo-relocation.sh`** (always on, no opt-in) stops Claude Code itself from performing an unsupported `mv`/`rsync --remove-source-files` of this checkout's root (or an ancestor of it) and points at `relocate-claude-config` instead. It's a best-effort guard against the common literal-path case, not a hard security boundary: a source argument reached only through a shell variable, command substitution, or a preceding `cd` fails open (allow) rather than deny. In that case the command never invokes `relocate-claude-config`, so its destination-side validation never runs either — the repo, and every hook symlink under `~/.claude/hooks/`, can land anywhere, unchecked, not merely broken stow symlinks. See [`docs/hooks.md`](docs/hooks.md) for the full documented known gaps.
2. **`relocate-claude-config`** is the single supported command for both deliberate relocation and after-the-fact repair:

   ```bash
   relocate-claude-config <new-path>          # repo hasn't moved yet: unstows, mv's, re-stows
   relocate-claude-config --repair <new-path> # repo already moved outside a Claude Code session
   ```

   The primary form unstows the current checkout, moves it, and re-stows at the new location — do not run it while other Claude Code sessions are active, since every hook under `~/.claude/hooks/` is briefly absent between the unstow and re-stow steps, and a concurrent session's tool call in that window gets a hard deny. `--repair` is for when the checkout was already moved outside any Claude Code session (a manual `mv`, a Finder drag, a sync-tool restore, or a crash mid-relocation). It quarantines every dangling symlink directly under `~/.claude` or `~/.local/bin`, plus a dangling tree-folded `~/.claude`. It never deletes a file or directory. Names that start with a dot are skipped. It then re-stows at the location you give it. Both modes canonicalize the destination and refuse one outside `$HOME` unless you pass `--allow-outside-home`.

   - Run `./install.sh` after pulling and before relocating, because the installed copy is the one that runs.
   - Both modes also re-link the `claude-skills` package at `~/.claude/skills`, with a stow that passes no `--adopt`. A link at one of its top-level paths that no longer resolves moves to `~/.claude-config-relocate-backup/<name>.<suffix>` first, a name unique to each move, and the output names each move. A real directory at `~/.claude/skills` is left alone and reported, as `install.sh` does.
   - Both modes also re-point links in each config dir listed in `~/.claude/transcript-config-dirs`, other than `~/.claude` and any dir inside the checkout. With no such file in `~/.claude` when this step runs, it does nothing.
     - A link at one of this repo's package paths in that dir, nested ones included, now points to that path in the new checkout when it no longer resolves and its text ends in `/claude/.claude/<path>` or `/claude-skills/<path>` for its own `<path>`. The new text is relative, as Stow writes it.
     - This holds whichever checkout the old text named, one on a volume not mounted during the run included. The backup copy keeps the old link text.
     - A copy of each old link goes to `~/.claude-config-relocate-backup/<name>.L<line>.<suffix>` first. A failed replacement leaves the old link in place. One that fails because it changed during the run, or at its rename, also leaves its backup copy, and each retry before the fix can add another.
     - Nothing else in the dir changes, so an entry tracked since that account was last installed stays unlinked until its own installer runs.
     - Output names a listed dir only by its line number. One line per dir gives how many links it re-pointed, could not re-point, and left alone, and how many directories it could not search. Each link left alone is named on its own line. This command did not touch it, so re-link or remove it yourself.
     - This step runs after the relocation's own steps. Interrupting a run that blocks on a listed dir, such as one on an unreachable mount, leaves those steps done. An error printed earlier for a package that failed is not repeated in a closing line.
     - The run prints `checking line <N> of ~/.claude/transcript-config-dirs` before it first probes a listed dir, and `walking the dir on line <N> …` before it walks one. The last such line an interrupted run printed names the line to take out of the list or make reachable.
     - After an interrupted run, run `relocate-claude-config --repair [--allow-outside-home] <new-path>`, with the flag when the first run passed it. When it succeeds it prints `Done.` and the manual steps.
       - An interrupted run prints no closing text: no `Done.` line, reminders, manual steps or retry line.
       - After an interrupted primary-form run, reopen open shells and Claude Code sessions, because the retry does not print the primary form's reminder that they still hold the old path.
     - An interrupted run can leave a `.<name>.relocate-claude-config.<pid>` link beside the link it was replacing. It is safe to delete. It can also leave an empty file in `~/.claude-config-relocate-backup`, which is safe to delete too.
     - `--repair <new-path>` re-points every listed account's matching links into `<new-path>`, so that destination is trusted for every listed account, not only `~/.claude`.
     - Listing a dir in the file gives this command write access to its links. Taking it out of the list keeps the command away from it, and also drops it from the transcript tools' scan (`docs/transcript-analysis.md` § "Corpus scope: the declared-roots file"). This command accepts any existing absolute directory in the file, including one the transcript tools skip.
   - Both modes also run `git worktree repair` for the checkout's linked worktrees, as their last step.
     - It runs only when the checkout's `.git` is a directory, and it names each real directory holding a `.git` file at `<new-path>/.claude/worktrees/<name>` or `<new-path>/.claude/worktrees/<ticket>/<name>`, the two shapes this repo's branch-naming convention produces. Each of those worktrees and the checkout link to each other again, a locked or dirty one included. One nested deeper is reported as not repaired.
     - The same repair reaches every other existing linked worktree the checkout records, such as an unmoved one outside it. A `--repair` destination's worktree records choose which existing directories `git worktree repair` may write a `.git` file in, and the run names each one it does not pass to git, before the repair. To link one back to another checkout, run `git -C <other checkout> worktree repair <path>`. When such a directory held no `.git`, git creates one that makes it a worktree of this checkout.
     - A checkout whose `.git` is a symbolic link or a file is reported, and no worktree is repaired.
     - After the repair, the output names each linked worktree the checkout records at a path that does not exist, such as one outside the checkout that moved, one on an unmounted volume, or one deleted by hand. The run still exits 0, and nothing is pruned or deleted.
     - If the run stalls after the `repairing linked worktrees of <path>` line, interrupt it. git reads every recorded worktree's path, so one on an unreachable mount can block it. Then recover:
       - Make that mount reachable.
       - Or, once you know that directory no longer exists, such as on a volume that was wiped or retired, remove that worktree's record yourself. A directory on an unreachable mount is not gone, so never conclude that by reading its path.
       - Then follow the interrupted-run steps above.
   - Exit 3 means the checkout has already moved, or `--repair` already linked the `claude` package, and re-linking a package, re-pointing a listed config dir, or repairing the checkout's linked worktrees, named on stderr, failed.
     - The common causes are:
       - Something in the way at `~/.claude/skills`, such as a real file or directory, or a live symlink that is not this checkout's `claude-skills` link. Move it aside.
       - A checkout with no `claude-skills/` directory. Update the checkout to a commit that has it, then run `./install.sh` from it. The failed run already replaced the installed script with the checkout's own, so a retry before then links nothing.
       - `--repair` run while `~/.claude` is a live symlink into the checkout. Replace the symlink as the output describes.
       - A listed config dir, shown as `transcript-config-dirs:line-<N>`. The error lines above name the step that failed, which points to one of these:
         - a dir this command cannot search;
         - an unwritable listed dir, or an unwritable dir under it, when one of its links needs re-pointing there (a dir with nothing to re-point is not written);
         - an unwritable backup dir, when some listed dir holds a link that needs re-pointing;
         - a link it cannot re-point for another reason.
       - The linked worktrees, shown as `linked-worktrees`: an error git reports for a linked worktree or a failed listing, such as an ownership mismatch git reports or a `.git` directory git does not open as a repository. Confirm the checkout's owner is trusted before overriding git's ownership check, and scope any override to that checkout.
     - The output names the cause and, for the symlinked `~/.claude`, the fix.
     - Fix the cause, then run the `--repair` command the output ends with. That run moves every dangling entry `--repair` finds, as described above, not only those the move broke. The primary form must not be re-run. For a listed dir, the other way out is to delete its line from `~/.claude/transcript-config-dirs`.
   - Exit 1 from the primary form depends on the last of the `unstowing <old>`, `moving <old> -> <new>` and `mv failed` lines it printed, since an error line or Stow's own output always follows one:
     - With none of them, a precondition failed and nothing changed.
     - With `unstowing <old>` and no `moving <old> -> <new>`, the unstow itself failed, so some `claude` links may be absent. The exit status is Stow's own, which can be 2. Fix the error and re-run the primary form.
     - With `mv failed`, nothing moved. Fix the cause and re-run the primary form. The restore stow after that line can itself fail. It then exits with Stow's own status, which need not be 1, and the `claude` links may be absent. Re-running the primary form still recovers.
     - With `moving <old> -> <new>` and no `mv failed` line, the checkout moved. That covers a failed `mkdir` before `re-stowing at <new-path>` and any failure after it, with the exit status the failing command's own, as the status bullet below says. Fix the error, then run `relocate-claude-config --repair [--allow-outside-home] <new-path>`, with the flag when the primary run passed it.
   - After an exit 1 from `--repair`, fix the error and re-run the same command. When the cause is a failed move of a dangling link into `~/.claude-config-relocate-backup` (`could not move ... into ...`), entries moved before the failure stay in that directory, and the output names each.
   - After a failed `claude` stow, or a failed manifest or installed-copy write, whatever the exit status, read the last `re-stowing at` or `stowing at` line the run printed.
     - After `re-stowing at`, the checkout moved and the arguments were not bad, so the retry is the `--repair` command above.
     - After `--repair`'s `stowing at`, the retry is re-running the same command, since only the primary form prints `re-stowing at`.
     - The exit status is the failing command's own, so it can be 1 or 2, or any other the command returns, 3 included. It does not identify the cause, and the output lines are the contract.
     - Stow 2.4.1 was observed to return 1 for a conflict and 2 for a missing package directory.
     - Neither code is defined by this script or documented by Stow, whose error is a bare die.
   - Both modes exit 1 before changing anything when `~/.claude-config-relocate-backup` exists and is a symlink or is not a directory, a symlink made on purpose to another volume included.
   - The script does not do the following, which stay manual:
     - Config dirs not listed in `~/.claude/transcript-config-dirs`, or listed there and reported as not re-linked, keep their links into the old location. To have this command re-link one, list its absolute path in that file, or correct the line a warning names, or make its dir reachable, then run `relocate-claude-config --repair [--allow-outside-home] <new-path>`, with the flag when the first run passed it.
       - A profile whose `settings.json` is a rendered regular file keeps loading its last render and its registrations until it is re-rendered.
       - Every other link into the old checkout dangles there, among them `CLAUDE.md`, `agents`, `rules`, `scripts`, `hooks`, `skills` and `settings.base.json`.
       - A hook that reads the account's own `scripts` link, such as `activate-handoff-bypass.sh`, cannot run what it needs until the dir is re-linked.
       - A profile whose `settings.json` is still a stow symlink dangles with those links and has no deny rules or hooks.
       - A re-link leaves a render of that profile undone, so run `CLAUDE_CONFIG_DIR=<dir> ~/.claude/scripts/render-settings.sh` after it.
       - Listing a dir there also adds it to the transcript tools' scan when it holds `projects/`.
       - A link reported as left alone is not touched, so re-link or remove it yourself.
     - Any other account that registered this repo's marketplace, listed or not, still records it at the old location. `CLAUDE_CONFIG_DIR=<dir> register-marketplace` re-points its marketplace registration. `register-marketplace` registers from that account's last render until it is re-rendered, and exits 0 with "nothing to register" when that account's `settings.json` does not resolve.
     - A linked worktree reported as not repaired, or every one when the run said it repaired none, is not linked to the checkout. Run `git -C <new-path> worktree repair <path>` with its current path once it is reachable. Remove a listed path's record yourself only after you confirm its directory is gone, because it may be a worktree that moved, or one on a volume that is not mounted, and still exists.
     - Anything outside this repo that names the old path, such as a scheduled job or a shell startup file, still names it.

   A one-line manifest, `~/.claude-config-source`, records the checkout's current absolute path — `install.sh` writes it, and `relocate-claude-config` reads and rewrites it — so the command can find the checkout even when the `~/.claude` symlinks it depends on for everything else are the very thing it's asked to fix. `relocate-claude-config` is installed as a **real file copy** (`install -m 755`), not a stow symlink, since a stow-managed wrapper would inherit the exact failure it exists to repair.

**Optional, manual, macOS-only hardening:** `chflags uchg <repo-root>` (clear with `chflags nouchg <repo-root>`) makes macOS refuse to rename or delete the checkout's top-level directory entry, even for the owner, without an explicit `nouchg` first. It is not wired into `install.sh` and never will be by default: Linux's equivalent (`chattr +i`) needs root, so the mechanism would silently cover macOS only; and even on macOS, the flag also blocks creating, removing, or renaming any entry *directly inside* the flagged directory — a `git pull` or `git checkout` that adds or removes a top-level file in this repo would fail outright. If you want the extra defense-in-depth and accept that tradeoff, set it yourself; it is not something any script here toggles automatically.

### Private-project redaction

This repo is public — any project codename, organization name, or tracker-ID that lands in a commit or PR description ships to the world. `claude-config` defends against that in three tiers:

1. **Tracker-ID and structural-shape scan** (always on in a gated repo, no setup) — `deny-private-project-refs.sh` blocks `git commit`, `gh pr create`, `gh pr edit`, `gh issue create`, `gh issue comment`, `gh issue edit`, and mutating `gh api` calls whose content carries `[A-Z]{2,}-\d+` tracker tokens outside an OSS-prefix allowlist, or one of five structural shapes (see [The five structural detectors](docs/private-project-redaction.md#the-five-structural-detectors)).
2. **Private-projects blocklist** (opt-in) — the same hook reads a user-local `<config-dir>/private-projects.md` and blocks any commit or PR whose content matches a listed project name (case-insensitive, whole-word). `install-dev.sh` requires this file to exist before setting up a contributor's `.venv`, so the opt-in isn't silently skippable at first setup.
3. **Reviewer discipline** — what the hook can't catch: structural fingerprints (a verbatim RLS policy, a rare column-naming pattern) and private-corpus provenance (a fact known only through exposure to private engagement material, whether quoted, computed, or recalled) are a review responsibility, not a mechanical one.

The repo-root [`CLAUDE.md`](./CLAUDE.md) "Redact private-project-identifying content" rule defines *what* to keep out; the hook is the mechanical enforcement of tiers 1–2. The hook runs in claude-config and its forks (origin URL contains `claude-config` or `workflow-gates`), and in any other repo that commits `.claude/private-projects-optin`; see [`docs/private-project-redaction.md`](docs/private-project-redaction.md#opting-in-another-repository). For blocklist setup, file format, match semantics, the deny-message contract, and the fork-contributor path, see [`docs/private-project-redaction.md`](docs/private-project-redaction.md).

### Auto mode

[Auto mode](https://code.claude.com/docs/en/permission-modes) replaces per-action permission prompts with a background classifier that evaluates each tool call before it runs, blocking anything irreversible, destructive, or targeted outside your environment. This repo adds two things on top of the stock feature:

- **`claude-auto` wrapper** — resolves a model mismatch, not a plan restriction, for whoever's session model resolves to `opusplan` (Opus in plan mode, Sonnet during execution) — a session model of `sonnet` is already valid for auto mode. Auto mode anchors a session to one concrete model for its entire lifetime, so `opusplan` itself isn't a valid session model for it. The wrapper starts a session directly in auto mode, taking the same `--model` flag as `claude` and falling back to Sonnet when you don't name one ([full precedence](docs/auto-mode.md)).
- **Hard-floor `permissions.deny` rules** — `settings.base.json` ships deny rules, rendered into the `settings.json` the classifier reads by `render-settings.sh`, that run *before* the classifier and cannot be overridden by any `autoMode.allow` entry, hard-blocking `sudo`, well-known secret-file reads, and select tool-availability entries (full list in [`docs/auto-mode.md`](docs/auto-mode.md)). These apply in every permission mode, not just auto mode.

For plan and model requirements, activation, the full hard-floor deny table, the `settings.overlay.json` `autoMode.environment` schema, and tuning commands, see [`docs/auto-mode.md`](docs/auto-mode.md).

### Output preferences

To customize response tone, formatting, and communication style, create `<config-dir>/output-preferences.md`. This file is user-local and never committed to this repo. It is loaded via an instruction in `claude/.claude/CLAUDE.md`'s Main session group (under Working Style), which applies to the main session and forks. The "Prose and Output Format" section, in the Agent Core group, also carries the non-personal prose rules — response shape, concision, sentence craft — and those apply to every session and subagent whether or not this file exists.

**Cap:** keep it under 50 lines — content beyond that competes with project context for the 200-line CLAUDE.md budget. Keep it to personal tone and style — rules already in the global CLAUDE.md apply regardless, and a second copy here costs context budget and drifts from the original.

**Template:**

```markdown
# Output preferences

- Tone: direct and calibrated — state things plainly; match certainty to evidence (no overclaiming, no hedging filler).
- Avoid emoji unless explicitly asked.
```

### Machine-specific overrides

Personal permission overrides belong in a repository's own `.claude/settings.local.json` (untracked, gitignored automatically) — Claude Code scopes this file to the repository root, not the user's home directory, so there is no single file that covers every repo on the machine at once. For a preference that should apply everywhere, use an environment variable exported from your shell profile instead — see the `ANTHROPIC_MODEL`/`CLAUDE_CODE_EFFORT_LEVEL` example in [Configuration files](#configuration-files) above. This does not apply to `disableArtifact`/`disableWorkflows`, which are a shared repo-wide default rather than a personal preference — see the next section for how to override those two specifically.

### Artifact and Workflow disabled by default

The built-in `Artifact` and `Workflow` tools are the two largest eagerly-loaded tool schemas in every session's system prompt, so `settings.base.json` sets `disableArtifact`/`disableWorkflows` to `true` by default; see [`docs/design-decisions.md` §31](docs/design-decisions.md) for the measurement. Two commands re-enable one tool for a single session, taking CLI-scope precedence over the shared default:

- **`claude-workflow`** — starts a session with the `Workflow` tool enabled (Artifact stays off). Takes the same flags and positional prompt as `claude`.
- **`claude-artifact`** — same, for the `Artifact` tool.

To flip the default itself rather than opting back in per session, set `disableWorkflows: false` (or `disableArtifact: false`) in a repository's own `.claude/settings.json` or `.claude/settings.local.json` — both outrank the User-scope default this repo ships.

## Context management

Claude Code compresses conversation history when the context window fills up. This config adds five layers to keep that process reliable.

### How it works

1. **Marker re-injection (automatic).** `session-marker-dashboard.sh` is registered with matcher `startup|clear|compact|resume`, so it fires on session start, after `/clear`, after compaction, and on resume. It emits `hookSpecificOutput.additionalContext` with the current state of all active review-skill gate markers, restoring marker knowledge in the resumed context automatically. You don't need to do anything for this to work.

2. **`/handoff` slash command (user-invoked).** When the task will continue in a fresh session, run `/handoff` to write a structured resume file at `<config-dir>/handoffs/<slug>-handoff.md` — durable, so it survives a reboot. The §1–§7 shape is defined inline in `claude-skills/skills/handoff/SKILL.md`. Claude recommends `/handoff` or `/compact` (which one: [`docs/handoff-nudge.md`](docs/handoff-nudge.md) "Compaction as an alternative to /handoff") once context crosses `nudge-handoff-near-context-cap.sh`'s computed threshold — 40% of the model's context window, capped at 150000 tokens (`HANDOFF_NUDGE_ABS_CAP` overrides it) — because cleaner context produces a higher-quality `/handoff` resume file, and every turn spent past a 150000-token prefix on the largest context window is waste. Resume with `resume-context --cwd <worktree-path> <config-dir>/handoffs/<slug>-handoff.md` when the handoff named a worktree, or `resume-context <config-dir>/handoffs/<slug>-handoff.md` alone from the main checkout — either form moves the file to a temp path and launches a new session with it loaded, consumption mechanical rather than dependent on the resuming session remembering to read or delete the file. `--cwd` launches the session in that directory outright, rather than depending on the invoker separately `cd`-ing there first. To resume inside the current process instead, after `/clear` or in a new session started in the same worktree, run `/resume-context`; it prints the shell command in place of loading when it cannot confirm the file belongs to this worktree. See [`docs/skills.md`](docs/skills.md) for when each path applies.
3. **Post-compaction authorization boundary restatement (automatic).** `restore-authorization-boundary-on-compact.sh` fires only on `compact`, re-injecting `hookSpecificOutput.additionalContext` that restates the irreversible-action confirmation boundary — advisory, not a gate. The opt-out is the `authorization_boundary_restore` key in `<config-dir>/claude-config.toml`. It silences only the boundary text, so the shipping statement is still emitted; see [`docs/hooks.md`](docs/hooks.md).
4. **Post-compaction state block (automatic).** `restore-session-state-on-compact.sh` fires only on `compact`, re-injecting `hookSpecificOutput.additionalContext` built by `compaction-context.py state` from the session transcript: the skills loaded this session with their SKILL.md paths, the branch's plan file, and the newest quoted prompts. It does not steer the summary itself. The only kill switch is removing its `settings.base.json` entry. A removal made only in the live `settings.json` is reverted at the next render with no message. The omissions, ceilings and the `python3` requirement are in [`docs/hooks.md`](docs/hooks.md).
5. **Compaction summary steering (automatic).** `steer-compaction-summary.sh` fires on a main-session `PreCompact`, manual or automatic, and prints a constant instruction text as plain stdout asking the summary to end with a `Continuity` section that reuses six of `/handoff`'s resume-file headings. It is advisory and built from no transcript or prompt text. Its next-step heading tells the resuming agent it may take a reversible step without asking. `docs/hooks.md`'s entry for `steer-compaction-summary.sh` gives where that step may come from, what the section does not authorize and the known limits. The only kill switch is the rollback in [`docs/hooks.md`](docs/hooks.md), which also lists its limits, the check order for a summary with no `Continuity` section, and the recovery when automatic compaction ends in "Autocompact is thrashing".

### When to use which

| Situation | Right action |
|---|---|
| Switching to an unrelated task | `/clear` (intent-driven, no percentage threshold) |
| Ending a session, will resume later | `/handoff` (produces resume file; the announce message after the write names the resume route) |
| Continuing the same task in the same session | `/compact [instructions]` (manual; the handoff nudge recommends it only when the criteria in [`docs/handoff-nudge.md`](docs/handoff-nudge.md) "Compaction as an alternative to /handoff" all hold, otherwise `/handoff` into a fresh session) |
| Context >83.5%: auto-compact fires | Happens automatically; marker state is restored by the hook, the summary is asked to end with a `Continuity` section, and the post-compaction state block re-injects skill paths, the plan file and the newest prompts (the state hook does not steer the summary itself; omissions: [`docs/hooks.md`](docs/hooks.md)) |

### Threshold reference

- 150000 tokens (default): the absolute-token cap for `/handoff`'s suggested threshold — this repo's own chosen ceiling, not a vendor-specified figure, overridable via `HANDOFF_NUDGE_ABS_CAP`. `nudge-handoff-near-context-cap.sh` computes the actual per-session threshold as the lesser of 40% of the resolved model's context window (200k or 1M, model-dependent) and this cap; see [`docs/handoff-nudge.md`](docs/handoff-nudge.md) for the per-model table and known limitations.
- 470000 tokens (default): `HANDOFF_NUDGE_BLOCK_AT`, the absolute token position past which a further re-arm hard-blocks (stderr + exit 2) instead of staying advisory, independent of how many re-arms preceded it. Overridable via `HANDOFF_NUDGE_BLOCK_AT`; see [`docs/handoff-nudge.md`](docs/handoff-nudge.md) for why this point and the surviving exits from a block.
- ~83.5%: auto-compact trigger (community-reported; configurable via `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`).
- Run `analyze-context` to inspect token usage for the current session.


## Tests

Pytest suite covering hooks (allow, deny, and ask paths) and skill description contracts. Pins live in [`requirements-dev.txt`](./requirements-dev.txt) (single source for CI + contributors):

```bash
./install-dev.sh   # from the main checkout's root: creates .venv, installs requirements-dev.txt, offers the pyright-lsp plugin (contributor only)
scripts/venv-run.sh pytest claude/.claude/ claude-skills/ plugins/ evals/
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/  # Python
scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck          # shell
```

`./install-dev.sh` builds `.venv` from the `python<X.Y>` that the `python-version` pin in `.github/workflows/tests.yml` names, and rebuilds a `.venv` on another minor. When it has to create or rebuild `.venv`, it exits with an error if that interpreter is not on PATH, because it installs no Python for you. A healthy `.venv` on the pinned minor needs no such interpreter. `claude/.claude/tests/test_ci_python_matches_dev_interpreter.py` fails when the interpreter running the suite differs from the pin. `./install-dev.sh` reads the pin from the `tests.yml` of the checkout it runs in. Two consequences:

- A worktree branch whose pin differs from main stays red on the parity test until the branch is updated from main or its pin change lands.
- A pin bump is verified by CI's run on the new minor, or by a `.venv` you build by hand.

ShellCheck takes no flags on the command line — they live in the repo-root
`.shellcheckrc`, so CI, the command above, and any editor integration agree.

The `.venv` lives only in the main checkout's root, and linked worktrees never inherit it. `scripts/venv-run.sh <tool> [args...]` finds that `.venv` through git and runs `<tool>` from its `bin/` directory, so the `scripts/venv-run.sh` commands above work unchanged at any depth. Run them from the root of the main checkout or of a linked worktree, since they are cwd-relative. The wrapper prepends that absolute `.venv/bin` to the tool's `PATH`, so the tool's children resolve bare names such as `python3` and `shellcheck` from the venv before system copies.

`./install-dev.sh` also offers to install `pyright-lsp@claude-plugins-official` at local scope, giving Claude Code sessions in this checkout Python diagnostics and navigation. Local scope records the plugin only in this checkout's gitignored `.claude/settings.local.json`. The install runs only when `claude-plugins-official` is already registered and you answer `y` at the prompt. If the marketplace is not registered, the script prints the `claude plugin marketplace add anthropics/claude-plugins-official` command instead. That registration applies to every project on your profile. A non-interactive run prints the `claude plugin install` command to run from this checkout instead of prompting. A local-scope install made from the main checkout root is active in Claude Code sessions anchored in a linked worktree under `.claude/worktrees/` too. See [`docs/design-decisions/pyright-lsp-installed-per-contributor.md`](./docs/design-decisions/pyright-lsp-installed-per-contributor.md) for why the plugin reaches contributors only, and only from an interactive terminal. The `pyright-langserver` binary needs to be on the PATH of the shell that launches Claude Code, and `./install-dev.sh` checks for it but does not install it:

- Prefer `pipx install pyright`. Without pipx, `python3 -m pip install --user pyright` works only on an interpreter that is not externally managed (PEP 668).
- Avoid `npm install -g pyright` where the global npm prefix is root-owned (common on stock Linux/WSL2); that fails with `EACCES`.
- Install outside `.venv`. A `.venv`-scoped binary is not on PATH for the process that launches Claude Code.
- On WSL2, confirm that `which pyright-langserver` resolves to the Linux-side binary, not a Windows-side one on an inherited PATH.

The suite runs under `pytest-xdist` (`-n auto`) by default; pass `-n0` to run serially for `-s` / `--pdb` / `-x` debugging.

Test trees under `claude/.claude/` that carry their own `conftest.py` are Python packages, so each tree's conftest resolves to a distinct module name. [`.claude/rules/test-tree-packaging.md`](./.claude/rules/test-tree-packaging.md) states what a new tree must add; [`claude/.claude/tests/test_pytest_collection_config.py`](./claude/.claude/tests/test_pytest_collection_config.py) enforces it.

`-n auto` resolves to the machine's logical CPU count. `select-tests.py` sizes `PYTEST_XDIST_AUTO_NUM_WORKERS` itself from the current 1-minute load average, never exceeding what `-n auto` would have picked. A run starting on an already-busy machine takes only the idle headroom instead of a full machine's worth. Check its stderr line for the count it picked. Running `scripts/venv-run.sh pytest claude/.claude/ claude-skills/ plugins/ evals/` directly has no such sizing; cap it manually:

- Set `PYTEST_XDIST_AUTO_NUM_WORKERS=<N>` in the environment.
  - Checks ahead of xdist's own core-count detection.
  - Applies to both a direct `scripts/venv-run.sh pytest` run and `select-tests.py`.
  - Wins over `select-tests.py`'s own sizing, which defers whenever the variable is already set.
- Or pass `-n <N>` on the command line for a single run. It wins over both. In a `select-tests.py` split run, only the parallel pass honors it (see the split-run list below).
- When running several suites at once, size it as logical cores divided by the number of concurrent runs you expect (e.g. a 16-core machine expecting four concurrent runs → `-n 4`). Check xdist's startup banner to confirm a run picked up the value.
- Agents' Bash-tool subprocesses inherit the environment `claude` had at launch rather than reading the shell live, so export it before starting that session — setting it afterward in a running session's terminal won't reach that session's test runs.

CI runs the same pin set on every PR and main push via `.github/workflows/tests.yml`. It runs pytest in two passes, each a matrix leg of one `test-slice` job: a parallel pass for everything not marked `timing`, and a serial pass for the `timing` tests, which flake under sibling-worker load. The required `tests` job passes only when every leg succeeds. To reproduce the serial pass locally, add `-m timing -n0` to the pytest command above.

For a faster local dev loop, `select-tests.py` runs pytest against just the test domains implicated by what you changed, instead of the whole suite. It computes the changed-file set as the merge-base diff against `origin/main` unioned with your dirty working tree. It then maps each changed path to its test domain. Any change it can't map with confidence fails open to running the full suite:

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
```

This is the required local command for agents, including in `/ready-for-review`. CI still runs the whole suite on every PR and main push — a deliberate choice, see [`docs/design-decisions/ci-stays-an-unconditional-full-suite-backstop.md`](docs/design-decisions/ci-stays-an-unconditional-full-suite-backstop.md).

`select-tests.py` splits a run into two pytest passes, as CI does:

- It runs a parallel pass for everything not marked `timing`, then a serial `-n0` pass for the `timing` tests.
- The serial pass leaves out tests marked `saturates_cpu`, each of which starts one busy process per CPU core. CI's serial step runs them.
  - A split run never runs them, so `-m saturates_cpu` selects nothing in a split run.
  - To run them locally, pass `-n 0 -m saturates_cpu`, which runs one unsplit pass, or run `scripts/venv-run.sh pytest <file> -m timing -n0`. `-n 1 -m saturates_cpu` runs nothing, because the test skips itself inside an xdist worker.
  - A plain `-n 0` run of a selection that includes `claude/.claude/scripts/tests` runs that test.
- The serial pass collects the whole selection and filters it with `-m`.
- Whether a selection holds `timing` tests is read from file text, so the mark must sit in the file pytest collects the test from. `test_pytest_collection_config.py` fails CI when it does not.
- With `--collect-only`/`--co`, a split run prints each pass's share, and the two shares together omit `saturates_cpu` tests. Add `-n 0` for one complete listing.
- A split run adds one more collection of the whole selection plus the serial pass's wall time.
- It skips the serial pass when the parallel pass exits 3 or 4 or is killed by a signal.
- It runs one unsplit pass instead when:
  - your `-n` is 1 or less, since one worker has no sibling workers for the serial pass to protect;
  - `PYTEST_XDIST_AUTO_NUM_WORKERS` is 1 or less, and your `-n`, if any, is `auto` or `logical`;
    - When it is unset and the 1-minute load average is readable, `select-tests.py` sizes it from the CPU count and load, so a one-CPU machine runs one pass too.
  - an argument starts with `@`;
  - an argument is a bare `--`;
  - neither a selected file nor a path you pass contains `mark.timing`.
- Your arguments reach both passes, and the serial pass's `-n0` overrides your `-n`.
- A `-m` you pass combines as `(<expr>) and not timing` and `(<expr>) and timing and not saturates_cpu`. A `-m` inside a flag cluster such as `-vm`, or in `PYTEST_ADDOPTS`, is not recognized, and each pass's own `-m` overrides it.
- It does not read `PYTEST_ADDOPTS` or `--pdb` when it decides whether to split.
- It exits with the first non-zero code, the parallel pass's first. A pass that collected no tests, exit 5, defers to the other unless both did.
- Each pass writes report files such as `--junitxml` once, so the serial pass's file replaces the parallel pass's.
- `--lf` in a split run reads the cache the parallel pass just wrote. Once that pass clears the recorded failures, the serial pass runs every selected timing test. Pass `-n 0` for an exact rerun.
- A run where both passes fail may lose the parallel pass's `tmp_path` directories.
- The serial pass removes only this run's own sibling-worker load, not load from other processes on the machine.
- The interpreter that runs it must be able to import pytest.

Set `test_selection_tracking = true` in `<config-dir>/claude-config.toml` (off by default) to log every `select-tests.py` invocation's selection outcome to `<config-dir>/.test-selection-log.jsonl`, one JSON line per invocation. Each line always records the selection reason. For a full-suite fallback, it also records which changed path triggered it. When that invocation computed a load-aware worker count, it also records the worker count and the 1-minute load average. This makes fallback-to-full-suite frequency measurable instead of a stderr line that scrolls away. Like [`.permission-prompt-log.jsonl`](docs/permission-prompt-tracking.md#known-limitations), the log is append-only with no automatic rotation; trim it manually if disk space or data age is a concern. Its invocation frequency is structurally higher than that log's, since it appends on every `select-tests.py` run rather than only on an interactive permission dialog.

## Acknowledgments

Heavy reliance on official Anthropic documentation throughout: [Claude Code docs](https://code.claude.com/docs/en/), [permission modes reference](https://code.claude.com/docs/en/permission-modes), [auto-mode engineering deep dive](https://www.anthropic.com/engineering/claude-code-auto-mode), [skill best practices](https://code.claude.com/docs/en/skill-best-practices), and [Claude Code best practices](https://code.claude.com/docs/en/best-practices). Stow distribution pattern inspired by the GNU Stow community.

Bug reports and feature requests: [GitHub Issues](https://github.com/cordova-strategy/workflow-gates/issues). Security disclosures: see [SECURITY.md](./SECURITY.md).

## License

Released under the MIT License — see [LICENSE](./LICENSE).
