# claude-config

[![Tests](https://github.com/cordova-strategy/workflow-gates/actions/workflows/tests.yml/badge.svg)](https://github.com/cordova-strategy/workflow-gates/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Works with Claude Code](https://img.shields.io/badge/Works%20with-Claude%20Code-blueviolet)](https://claude.ai/claude-code)

**Status:** stable — actively maintained.

Portable [Claude Code](https://claude.ai/claude-code) global configuration: custom skills, PreToolUse hooks that gate `git commit` and PR-comment flows, and a custom statusline. Runs on any Unix-like system (Linux, macOS, WSL). Managed with [GNU Stow](https://www.gnu.org/software/stow/).

It adds a pipeline from `/plan-it` to `/respond-pr`, specialist reviewer agents, and private-project redaction.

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

I wanted a flexible but predictable Claude Code setup for large chunks of work, from security audits to feature work, without fixing the same agent mistakes repeatedly.

### How this repo is different from others

Agents confidently draw wrong conclusions, so this repo adds deterministic checks (hooks and markers) on top of their judgment. Its skills and instructions cite primary sources rather than popular opinion.

### How enforcement complements instructions

A CLAUDE.md instruction says "run code-review before committing"; the model can skip it. A PreToolUse hook denies `git commit` until a review marker matches the staged diff ([limits](SECURITY.md#scope)). Bundled Claude Code skills that overlap the review pipeline are [disabled by default](docs/skills.md#bundled-skills-disabled-by-default).

## Docs

- [`docs/design-decisions/`](docs/design-decisions/): why things work the way they do, one file per decision.
- [`docs/case-studies.md`](docs/case-studies.md): longer studies of individual decisions.
- [`docs/walkthrough.md`](docs/walkthrough.md): one contribution cycle with its review gates firing.
- [`docs/hooks.md`](docs/hooks.md), [`docs/skills.md`](docs/skills.md), [`docs/scripts.md`](docs/scripts.md): full references.
- [`docs/cursor-adapter.md`](docs/cursor-adapter.md): running these hooks under Cursor.
- [`docs/repo-relocation.md`](docs/repo-relocation.md): moving this checkout (`/repo-relocation`).
- [`CLAUDE.md`](CLAUDE.md) holds contributor rules for this repo. [`claude/.claude/CLAUDE.md`](claude/.claude/CLAUDE.md) holds the global instructions every session loads after install. Path-scoped rules live in [`.claude/rules/`](.claude/rules/) (this repo) and [`claude/.claude/rules/`](claude/.claude/rules/) (every repo).

### Notable patterns

Transferable ideas, if that is what you came for:

- [Content-addressed review markers](docs/design-decisions/content-addressed-review-markers.md): a marker records a hash of what was reviewed, and re-staging a change invalidates a commit review.
- [Continuity across compaction and sessions](#context-management): hooks report gate state after compaction, and handoff files are consumed when read.
- [Project-layer skills](docs/design-decisions/project-layer-composition.md): a consuming repo extends a base skill without forking it.
- [Round-capped review loops](docs/design-decisions/round-cap-consult-rearm.md): a review that is not converging must consult an architect.
- [Read-before-dispatch routing gate](docs/hooks.md): `require-routing-read.sh` blocks subagent spawns in `/plan-review` until `ROUTING.md` is read.
- [Post-crash session recovery](docs/scripts.md): `post-crash-sessions` finds and resumes orphaned sessions.
- [Multi-account transcript analysis](docs/transcript-analysis.md): most commands read every declared account.

## Quickstart

Meet the [Requirements](#requirements) first, including the **macOS** or **Ubuntu 24.04** steps there.

<!-- ci-fresh-install: quickstart — start -->
```bash
git clone https://github.com/cordova-strategy/workflow-gates.git ~/claude-config
cd ~/claude-config
./install.sh
```
<!-- ci-fresh-install: quickstart — end -->

This links each entry of `claude/.claude/` into a real `$HOME/.claude/` directory. The first `./install.sh` replaces an existing regular `~/.claude/settings.json`. It keeps only the top-level keys that `settings.base.json` does not define and the overlay may not set, plus the `env` names the overlay does not accept. When you have no `settings.overlay.json`, it also seeds one with the values from your file that the overlay accepts. When that file differs from `settings.base.json`, `./install.sh` first saves a mode-600 copy of it as `~/.claude/settings.json.before-install.<suffix>` and prints the path. [`docs/auto-mode.md`](docs/auto-mode.md#what-to-put-in-settingsoverlayjson) states what a render does with each key.

If you already have a `~/.claude/settings.json`:

- Your own permission rules and hooks in it stop applying, because the render takes `permissions` rules and `hooks` from `settings.base.json`.
- A symlinked `settings.json` becomes a regular file. The file it pointed at is neither changed nor copied, so later edits to that file have no effect.
- The saved copy can hold credentials, and nothing deletes it. Changing or removing a credential in `settings.json` leaves the old value in the copy.

### Updating after git pull

Edits to existing files and new files inside already-linked directories are on disk after `git pull`. A running session may need a restart.

To move from a symlinked `settings.json` to the generated one, pull and run `./install.sh` once. [`CHANGELOG.md`](CHANGELOG.md)'s `[Unreleased]` entry on `settings.json` says what carries over and what to do when git refuses the pull.

`settings.json` is generated, so a change to `settings.base.json` takes effect at the next Claude Code session start or resume of a profile that has rendered once, the next new bash or zsh shell, or the next `./install.sh` or `render-settings.sh` run, not on `git pull`. A change that a session start renders may first apply in the session after that one. [`docs/scripts.md`](docs/scripts.md)'s `ensure-settings-render.sh` entry lists the cases where a new shell does not render, and a case it does not list, such as zsh with `ZDOTDIR` set or an IDE or desktop launch, may not render either.

Re-run `./install.sh` after a pull that:

- adds an entry directly under `claude/.claude/`;
- adds a wrapper under `claude/.local/bin/`;
- changes what only the installer produces: the `~/.local/bin` copy of `relocate-claude-config`, plugin registrations or migrations;
- changes the stow package list in `claude/.claude/scripts/stow-packages.sh`, or `install.sh` itself.

To check a new file, run `ls "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/<path under claude/.claude/>"` (assuming no local file of yours has that name). "No such file or directory" means re-run the installer.

If you use the Cursor adapter, also run `python3 ~/.claude/scripts/cursor-adapter/cursor-adapter.py check` after a pull and follow any finding ([commands](docs/cursor-adapter.md)).

## Requirements

Once its bash check passes, `install.sh` first puts a copy of `settings.base.json` at a `~/.claude/settings.json` that is a dangling link, or that is missing where `~/.claude` is itself a symlink into this checkout, unless `jq` rejects the copy as not one JSON object or root runs it over a `~/.claude` that root does not own.

- **Operating system:** Linux, macOS, or WSL2. Native Windows is not supported; use [WSL](https://learn.microsoft.com/en-us/windows/wsl/install).
- **Shell:** bash 5.2 or newer, first on the PATH Claude Code starts with. macOS ships 3.2. Below the floor, `install.sh` exits and every gate denies with "could not source _lib.sh" (see `docs/hooks.md` § "Bash version").
- **Tools:** `stow`, `git`, `gh`, `jq`, `sha256sum`, `python3`, the `claude` CLI, and `timeout` or `gtimeout`. `install.sh` exits early if any are missing.
- **`dirname` and `readlink`:** both must be on the PATH Claude Code starts with. Without `dirname`, the gates that parse a command deny every command they check, and `require-worktree-for-file-writes.sh` allows what it would otherwise check. Without `readlink`, the gates that read a symlinked file deny it as unresolvable, and `deny-repo-relocation.sh` allows what it would otherwise check. `readlink -f` is missing on macOS before 12.3. `check-hook-dependencies.sh` warns at session start when either is missing, and a missing `dirname` also skips its shfmt check. `install.sh` checks neither tool. To check, run `command -v dirname` and `command -v readlink` separately from the shell that launches Claude Code.
- **`git` version:** git 2.43 or newer, first on the PATH Claude Code starts with. Debian 12 and Ubuntu 22.04 ship older ones. Only `install.sh` checks this, so re-run it from the shell that launches Claude Code to check.
- **`jq` version:** `review-pr-checkout.sh` needs a `jq` whose `jq -R -s` keeps NUL bytes (verified on 1.7 and 1.8.2 only). Otherwise the script exits 2 on every stacked PR with a non-empty delta.
- **`gh` version:** use GitHub's own `gh` package or another current build, 2.50.0 or newer. Ubuntu 24.04's archive has 2.45.0, which is too old.
- **`timeout` version:** must accept `-k` (GNU coreutils, or BusyBox 1.35.0 or newer; other implementations are unverified), or every gate hook denies. The Cursor adapter [needs GNU coreutils](docs/cursor-adapter.md). `install.sh` checks only that `timeout` or `gtimeout` is on its own shell's PATH. With neither `timeout` nor `gtimeout` on Claude Code's PATH, [some hooks run uncapped or skip work](docs/hooks.md#running-without-timeout).
- **Python:** `python3` 3.14 or newer, first on the PATH Claude Code starts with. `install.sh` exits if it is older; session start only warns. A project's `.python-version` pin can put an older one in front of the hooks, and `install.sh` checks only the directory it runs in (see `docs/hooks.md` § "Python version").
- **`shfmt` version:** shfmt 3.14.0 exactly, first on the PATH Claude Code starts with. Hooks that parse a command deny it without a working shfmt, so install it before pulling. On Linux amd64 and arm64, when yours is missing or a different version, `install.sh` downloads the `mvdan/sh` release binary from GitHub, checks it against a pinned SHA-256 and installs it as `~/.local/bin/shfmt`, replacing any file there. On other platforms it exits instead. See `docs/hooks.md` § "Gate deadlock recovery". To install it yourself:
  - **Release binary:** download the v3.14.0 asset for your platform, check it with `sha256sum --check` against the digest from `gh release verify v3.14.0 -R mvdan/sh` (needs a logged-in `gh` with that command), name it `shfmt`, and make it executable.
  - **Go:** `go install mvdan.cc/sh/v3/cmd/shfmt@v3.14.0`, never `@latest`.

  Put its directory first on the PATH Claude Code starts with. Everything in that directory then shadows the hooks' own tools, so prefer a directory that holds only shfmt and that only you can write to. `go install`'s shared directory cannot meet that.
- **zsh:** Hooks that parse a command read it as bash, so they can deny zsh-only syntax, and some zsh behavior is [judged wrongly](docs/design-decisions/tokenizing-gates-parse-with-shfmt.md).
- **Optional:** `pytest`, to run the [tests](#tests).
- **Claude Code CLI:** only the latest release is supported. Update Claude Code before installing or pulling. On an older release Claude Code may ignore or reject the `onFailure` field the gates use, so the gates, the permission deny and ask rules and credential redaction may not take effect (unverified). If you pulled first, update Claude Code, restart it, and confirm `/hooks` lists the gates and `/permissions` shows the deny rules.

**macOS:** `bash` 5.2 or newer and `sha256sum` come from Homebrew. `sha256sum` ships in GNU `coreutils`. Install with `brew install bash coreutils`, put Homebrew's bin directory before `/bin` on PATH (`export PATH="$(brew --prefix)/bin:$PATH"`), then add the gnubin directory to PATH so the unprefixed `sha256sum` resolves: `export PATH="$(brew --prefix coreutils)/libexec/gnubin:$PATH"`.

**Ubuntu 24.04, including on WSL2:** on Windows, create the distro first with `wsl --install -d Ubuntu-24.04`. Install the tools:

<!-- ci-fresh-install: ubuntu-packages — start -->
```bash
sudo apt update
sudo apt install -y curl
sudo mkdir -p -m 755 /etc/apt/keyrings
sudo curl -fsSL -o /etc/apt/keyrings/githubcli-archive-keyring.gpg https://cli.github.com/packages/githubcli-archive-keyring.gpg
sudo chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" | sudo tee /etc/apt/sources.list.d/github-cli.list >/dev/null
sudo apt update
sudo apt install -y stow git gh jq
```
<!-- ci-fresh-install: ubuntu-packages — end -->

If a line in that block fails, fix it and run the block again, because the last line can otherwise install the archive's `gh`, which is too old.

Then, before the [Quickstart](#quickstart) commands:

- Put a `python3` that meets the **Python** requirement above first on PATH. Ubuntu 24.04's own `python3` is older.
- [Install Claude Code](https://code.claude.com/docs/en/setup) and confirm that `claude --version` prints a version and, on WSL2, that `command -v claude` prints a path outside `/mnt/`, where a Windows install would be. If a check fails, sign out and in again.
- On WSL2, run the Quickstart inside the distro and clone into its own filesystem, not under `/mnt/c`.
- If `~/.claude/CLAUDE.md`, `~/.claude/statusline-command.sh` or `~/.claude/skills` already exists as a real file or directory, move it aside, because the install stops on it. Nothing in what you move applies afterwards. After the install, `CLAUDE.md` links to a tracked file in the clone, so keep personal values out of it. Your own permission rules and hooks in `~/.claude/settings.json` stop applying too. [Machine-specific overrides](#machine-specific-overrides) covers per-repository permission rules and environment variables.

**PATH:** script wrappers install to `~/.local/bin/`.

- **bash, zsh:** `install.sh` adds it to PATH in `~/.bashrc` and `~/.zshrc`; for a symlinked rc file it uses a sourced `.local` companion or prints the line to add. Restart your shell afterward.
- **fish:** run `fish_add_path ~/.local/bin` once.
- **Settings render block:** `install.sh` also appends a second marked block, between `# BEGIN claude-config: ensure settings.json render` and `# END claude-config: ensure settings.json render`, to the same files. It runs `ensure-settings-render.sh` in every new shell that reads them, which re-renders `settings.json`. Deleting those two lines and everything between them removes it until the next `./install.sh` run re-adds it. [`docs/scripts.md`](docs/scripts.md)'s `ensure-settings-render.sh` entry covers which non-interactive shells run it.

Verify with `command -v cleanup-merged-branches`.

**Existing users:** re-run `./install.sh` once to apply owner-only permissions to `~/.claude` and `~/.claude.json`, which `git pull` does not do.

`install.sh` renders only the default `~/.claude` profile; [`docs/security-hardening.md`](docs/security-hardening.md#limitations) covers any other profile.

Before pulling a change that raises a version floor, changes a required version or adds a required tool, update or install that tool from a terminal, restart running Claude Code sessions, and pull from a separate terminal. `update-claude-config-plugins` can be such a pull. If gates deny afterward, see `docs/hooks.md` § "Gate deadlock recovery".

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

Hooks gate several of the transitions between skills.

```mermaid
flowchart LR
    A[/plan-it/] --> B[/plan-review/]
    B -->|"require-plan-review.sh"| EPM([ExitPlanMode / present to user])
    EPM --> C([Write code])
    C --> D[/code-review/]
    D -->|"require-code-review.sh"| E([git commit])
    E --> F[/ready-for-review/]
    F -->|"require-ready-for-review.sh"| G([git push / PR open])
    G --> H([Review comments arrive])
    H --> I[/respond-pr/]
    I -->|"require-respond-pr.sh"| J([PR replies posted])

    K([Session start]) -->|"capture-session-id.sh\nwrites session-id for marker lookup"| D
    K --> F
```

**Skills in the pipeline:**

- **`/plan-it`**: write the implementation plan.
- **`/plan-review`**: review the plan.
- **`/code-review`**: review the code.
- **`/skill-review`**: audit changed skills (hook-enforced by the [`skill-management` plugin](docs/skills.md#project-scoped-plugins)).
- **`/agent-review`**: the same for agent files, run by `/code-review` ([not hook-enforced](docs/skills.md#skill-architecture-notes)).
- **`/ready-for-review`**: final tests and cumulative review before push.
- **`/pr-description`**: write or verify a PR body.
- **`/respond-pr`**: answer PR comments with `[Claude Code]` attribution.

[`docs/hooks.md`](docs/hooks.md) describes the hooks, with their triggers and limits.

### Statusline

```
Opus 4.7 [###-------] 32% • 5h:7% • 7d:24% • $1.24 • ~/MyCode/proj • (main)
```

`statusline-command.sh` shows model, context used, 5-hour and 7-day capacity (subscription), session cost (API), directory, branch, a link to the branch's open PR colored by review state, and the account email and plan. The account segment follows `CLAUDE_CONFIG_DIR`.

### Plugins (marketplace)

Skills that apply to only a few projects are plugins under `plugins/<name>/`, listed in `.claude-plugin/marketplace.json`. `./install.sh` registers the `claude-config` marketplace and, from this checkout, installs the plugins `.claude/settings.json` enables. You can also register it [by hand](docs/skills.md#project-scoped-plugins) or [for another profile](docs/scripts.md).

At session start, plugins that a trusted repo's `.claude/settings.json` enables can install without a prompt; `plugin_bootstrap = false` [turns that off](docs/hooks.md#utility-hooks).

Install one in a consumer repo with `claude plugin install <name>@claude-config --scope project`:

- **`lovable-cloud`**: Lovable Cloud knowledge fields, edge-function auth and migration sync.
- **`skill-management`**: a commit-time `SKILL.md` validator and `/skill-review`. When needed, it creates a venv at session start and `pip install`s `pyyaml` from PyPI.
- **`claude-hook-review`**: review playbook for hooks.
- **`plugin-semver`**: versioning rules for Claude Code plugins, with a commit gate.
- **`npm-semver`**: versioning rules for published npm packages, with a commit gate.
- **`linear-formatting`**: Linear comment and issue-link formatting.
- **`issue-triage`**: report-only triage of open issues via `/issue-triage`. Install only where all of these are acceptable:
  - agents run with your `gh` credentials and unrestricted `Bash` on untrusted issue and comment text;
  - only prompt rules stop writes or targeting another repo;
  - artifacts are kept unredacted.

Upgrade bash and Claude Code to the versions in [Requirements](#requirements) before installing or updating `skill-management`, `plugin-semver`, `npm-semver` or `lovable-cloud`, which ship gates. Upgrade before pulling too, because a plugin loaded from this checkout updates on pull. Below the bash floor a gate denies every call it is registered for: all `Bash` (`skill-management`), all `Write` (`lovable-cloud`), or `git commit` (the two semver plugins).

### Agents

Agents ship in `claude/.claude/agents/`.

**Reviewer subagents** — eight stack-agnostic personas spawned by `/plan-review` and `/code-review`:

- **`ciso-reviewer`**: security.
- **`staff-backend-engineer`**: APIs, errors, retries, application schema.
- **`staff-frontend-engineer`**: UI, state, data fetching, accessibility.
- **`staff-data-engineer`**: migrations, pipelines, ingestion.
- **`staff-analytics-engineer`**: warehouse modeling.
- **`staff-platform-engineer`**: CI/CD, IaC, shell, observability.
- **`staff-product-engineer`**: spec fidelity and backward compatibility.
- **`staff-sdet`**: testability and coverage.

They write findings to `agent-reviews/`. See why the [roster](docs/design-decisions/specialist-reviewer-roster.md) is what it is and how to [change it](docs/design-decisions/reviewer-persona-roster-operations.md).

**Other agents:**

- **`skill-fidelity-reviewer`**: run by `/ready-for-review` to check that invoked skills were actually followed.
- **`comment-discipline-reviewer`**: reviews comment and doc prose for `/code-review` and `/plan-review`.
- **`code-writer`**: implements delegated changes and self-reviews them.

### Configuration files

- **`settings.base.json`**: hooks, statusline and hard `permissions.deny` rules, with no default `model`, `theme` or `tui`. Opus judgment comes through `plan-architect`. `ANTHROPIC_MODEL` and `CLAUDE_CODE_EFFORT_LEVEL`, exported from your shell profile, override the model and effort level without a `settings.json` write.
  - `settings.json`, the file Claude Code reads, is generated. `render-settings.sh` merges `settings.base.json` with an optional, untracked `settings.overlay.json`, and `install.sh` runs it ([`docs/scripts.md`](docs/scripts.md)).
  - A hand edit to a key that base or the overlay owns is reverted at the next render, while other keys carry forward ([which is which](docs/auto-mode.md#what-to-put-in-settingsoverlayjson)).

### Scripts

Scripts live in `claude/.claude/scripts/`; user-facing ones get wrappers in `~/.local/bin/`. See [`docs/scripts.md`](docs/scripts.md).

## Configuration

See [SECURITY.md](./SECURITY.md) for what the hooks do and don't protect against.

### Worktree enforcement

Concurrent sessions sharing a working tree can wipe each other's uncommitted work ([example](https://github.com/anthropics/claude-code/issues/34327)). So, by default in every repo:

- `require-worktree-for-git-writes.sh` denies non-read-only git commands whose working directory it reads as the main working tree.
- `require-worktree-for-file-writes.sh` denies `Edit`, `Write` and `MultiEdit` there, except under `~/.claude/` or `$CLAUDE_CONFIG_DIR`.

The config key is [`worktree_required`](docs/config-file.md). A committed `.claude/worktree-required` overrides that key and the [opt-out file](#turning-enforcement-off).

Both hooks also lock a linked worktree to the first session that writes into it. A dead session's lock is [taken over automatically](docs/design-decisions/auto-clear-dead-pid-worktree-lock.md); if that fails, the deny says what to do. The hooks also deny writes, and never clear the lock, for:

- another session's `isolation: worktree` subagent lock, whether that subagent is running or has exited;
- an unreadable lock.

Once no agent is working there, you, not the agent, clear either with `git worktree unlock <path>`.

Limits: a git write redirected in a way the hook does not read (such as `--git-dir` or `GIT_DIR=`) is judged in the wrong directory, so it can reach the main tree or another session's worktree. The git hook judges nothing when the session's directory is not in an enforced working tree. Each hook's header lists other known gaps, including git writes the git hook never judges.

#### Requiring enforcement for every contributor

Commit `.claude/worktree-required`:

```bash
cd path/to/your/repo

mkdir -p .claude
cat > .claude/worktree-required <<'EOF'
# Claude Code worktree enforcement marker.
# Presence of this file keeps worktree enforcement on in this repo,
# whatever any opt-out or machine-level false setting says.
# See https://github.com/cordova-strategy/workflow-gates for details.
EOF

grep -qxF '.claude/worktrees/' .gitignore 2>/dev/null || echo '.claude/worktrees/' >> .gitignore

git add .claude/worktree-required .gitignore
git commit -m "Require Claude Code worktree enforcement for every contributor"
```

Deleting the file returns the repo to the `worktree_required` setting.

#### Working inside a worktree

Do non-trivial work in a [git worktree](https://git-scm.com/docs/git-worktree), a separate working directory and branch sharing the same repo:

```bash
git worktree add .claude/worktrees/my-feature -b my-feature
cd .claude/worktrees/my-feature
# work happens here; git commit/push/etc. pass through the hook cleanly
```

You, not the agent, move any uncommitted or unpushed main-tree work. A worktree the agent makes with `worktree-ensure.sh` starts from the fetched default branch without it.

For `isolation: worktree` agent dispatches, see Agent Briefing in `claude/.claude/CLAUDE.md`.

Enforcement leaves an untracked `.claude/worktrees/` in each repo, so exclude it machine-wide (remove the line to undo):

```bash
f=$(git config --path --get core.excludesFile || echo "${XDG_CONFIG_HOME:-$HOME/.config}/git/ignore")
mkdir -p "$(dirname "$f")"
grep -qxF '**/.claude/worktrees/' "$f" 2>/dev/null || printf '\n%s\n' '**/.claude/worktrees/' >> "$f"
```

Otherwise `git add -A` can commit live worktrees. Docker builds, test runners and watchers run from the main tree also see them; exclude them in each tool's ignore file.

#### Turning enforcement off

To exempt one working tree, add an untracked `.claude/worktree-optout` at its root (a committed one would exempt everyone):

```bash
root=$(git rev-parse --show-toplevel)
mkdir -p "$root/.claude" && touch "$root/.claude/worktree-optout"
f=$(git rev-parse --git-path info/exclude)
mkdir -p "$(dirname "$f")"
grep -qxF .claude/worktree-optout "$f" 2>/dev/null || printf '\n%s\n' .claude/worktree-optout >> "$f"
```

You, not the agent, run this. A repo needs it when:

- An unattended `claude -p` run writes in the main tree.
- A git write targets another repository, or a non-repository, via a literal `cd` or `-C`. Add the opt-out to the working tree the session runs in. A linked worktree needs its own.
- The build or tests need git-ignored files. A new worktree holds only tracked files.

To turn enforcement off in every repo without a `.claude/worktree-required`, set `worktree_required` to `false`:

```bash
~/.claude/scripts/config-set.sh worktree_required false
```

- The command writes the config dir your shell resolves, so run it once in each account that has its own `CLAUDE_CONFIG_DIR`.
- An agent runs it only if you ask in that session.
- `./install.sh` also offers this.

Where `worktree-ensure.sh` cannot make a worktree:

- No remote, or an empty one (`no-origin-head`): use the opt-out.
- `origin` added without a clone: run `git fetch origin`, then `git remote set-head origin --auto`.
- Branch checked out in the main tree, or without a worktree: follow the script's output.

If `$HOME` is itself a git work tree, you, not the agent, create `$HOME/.claude/worktree-optout` and remove any `~/.claude/worktree-required`, which would override it. Without the opt-out, every directory under `$HOME` outside a nested repo counts as its main tree, so writes, `git init` and `git clone` there are denied, except file writes under `~/.claude/` or `$CLAUDE_CONFIG_DIR`.

### Autonomous shipping

Asked to do work, the agent commits, pushes the feature branch and opens the PR without pausing, and stops before merge. This applies in every repository.

- `require-diff-size-prompt.sh` denies a commit that would bring the branch's diff against its base to a [size threshold](docs/hooks.md#gate-hooks), and has the agent ask you to `Split now` or `Proceed anyway`. `Proceed anyway` releases the gate for the rest of that branch. It is a size prompt, [not a security control](docs/hooks.md#threat-model-tiers): it does not verify your answer and allows commits it does not measure.
- `advance-past-commit-stall.sh`, a Stop hook, continues a turn on a non-default branch that ends by asking permission to commit, push or open a PR, under [these conditions](docs/commit-stall-block.md#what-the-hook-does). `commit_stall_block = false` in `claude-config.toml` turns it off per account, not per repo.
- No setting turns off the Shipping rule in `claude/.claude/CLAUDE.md`. It tells the agent that a hold you state in-session wins, but nothing enforces that.
- Open sessions need a restart after a pull to see an updated Shipping rule.

Set up [server-side branch protection](docs/security-hardening.md#required-server-side-branch-protection) first, because `deny-default-branch-push.sh` misses some pushes.

See [what remains unchecked](docs/security-hardening.md).

### PR cost disclosure

`pr-description` can add session count, token volume and list-price dollars to PR bodies. Off by default. Read [what they disclose](docs/transcript-analysis-cost.md) first, because these figures can be sensitive. The setting applies to every repo on the account, public ones included.

```bash
~/.claude/scripts/config-set.sh pr_cost_disclosure dollars
```

`~/.claude/scripts/config-set.sh pr_cost_disclosure false` turns it off.

See [`docs/config-file.md`](docs/config-file.md) for how the key resolves.

### Prose tightening pass

`pr-description` tightens the PR body before checking it. On by default; to opt out ([details](docs/hooks.md#prose-tightening-opt-out)):

```bash
~/.claude/scripts/config-set.sh pr_description_tighten_prose false
```

### Permission-prompt tracking

Opt in to log which commands prompt for approval (local, only partly redacted; [details](docs/permission-prompt-tracking.md)):

```bash
~/.claude/scripts/config-set.sh permission_prompt_tracking true
```

### Error-mode analysis nudge

Off by default. After repeated denials, test failures or corrections, it can suggest `/error-mode-analysis` ([details](docs/error-mode-nudge.md)). `./install.sh` also offers it.

```bash
~/.claude/scripts/config-set.sh error_mode_nudge true
```

### Cost ledger recording

Off by default. `transcript-analysis.py cost-ledger --record` appends this ISO week's cost to a local ledger that outlives transcript cleanup. By default each row covers every project and every declared account. `--this-repo` narrows the projects. A week not recorded before its transcripts are deleted is lost. `./install.sh` also offers it ([details](docs/cost-ledger.md)).

```bash
~/.claude/scripts/config-set.sh cost_ledger_recording true
```

### Private-project redaction

Three tiers help keep private names out of this public repo. They catch honest mistakes and are [not a confidentiality control](SECURITY.md):

1. **Tracker-ID and structural scan** (always on in an opted-in repo): `deny-private-project-refs.sh` blocks some `git` and `gh` commands containing tracker tokens outside an OSS-prefix allowlist, or [structural shapes](docs/private-project-redaction.md#the-five-structural-detectors). Among others, it [never scans](docs/private-project-redaction.md#opting-in-another-repository) `gh pr comment`.
2. **Blocklist** (opt-in): names listed in `<config-dir>/private-projects.md` are blocked too, matched as whole words regardless of case. `install-dev.sh` requires the file.
3. **Reviewer discipline**: covers what the hook cannot catch, such as structural fingerprints and facts from private work, per [`CLAUDE.md`](./CLAUDE.md).

Repos [opt in](docs/private-project-redaction.md#opting-in-another-repository) with `.claude/private-projects-optin`. See [`docs/private-project-redaction.md`](docs/private-project-redaction.md).

### Auto mode

[Auto mode](https://code.claude.com/docs/en/permission-modes) replaces permission prompts with a classifier. This repo adds:

- **`claude-auto`**: starts a session in auto mode, using `ANTHROPIC_MODEL` or `sonnet` when you pass no `--model`.
- **Hard `permissions.deny` rules** for `sudo`, some secret-file reads and some tools, in every permission mode. `autoMode.allow` cannot override them.

See [`docs/auto-mode.md`](docs/auto-mode.md).

### Output preferences

Create `<config-dir>/output-preferences.md` for personal tone and style; it is never committed here. `claude/.claude/CLAUDE.md` loads it in the main session and forks. Don't repeat general prose rules in your file, because `claude/.claude/CLAUDE.md`'s "Prose and Output Format" section already covers them everywhere. Keep the file under 50 lines.

**Template:**

```markdown
# Output preferences

- Tone: direct and calibrated — state things plainly; match certainty to evidence (no overclaiming, no hedging filler).
- Avoid emoji unless explicitly asked.
```

### Machine-specific overrides

Put personal permission allow and deny rules in a repo's untracked `.claude/settings.local.json`. A `deny` or `ask` rule that must apply in every repo on the machine goes in managed settings (`docs/security-hardening.md` § "Enterprise rollout: managed settings"). `<config-dir>/settings.overlay.json` is the per-profile file for the [settings it accepts](docs/auto-mode.md#what-to-put-in-settingsoverlayjson). For a machine-wide preference that an environment variable can set, export that variable (such as `ANTHROPIC_MODEL`) from your shell profile.

### Artifact and Workflow disabled by default

These two tools have large schemas, so `settings.base.json` disables them ([measurement](docs/design-decisions/artifact-workflow-disabled-by-default.md)). `claude-workflow` or `claude-artifact` enables one for a session. To change the default for a repo, set `disableWorkflows` or `disableArtifact` to `false` in its `.claude/settings.json` or `settings.local.json`.

## Context management

Claude Code compacts history as the context window fills. This config helps work survive that.

### How it works

- **Gate state:** `session-marker-dashboard.sh` reports active review markers to the agent on start, `/clear`, compaction and resume.
- **Handoff:** `/handoff` writes a resume file under `<config-dir>/handoffs/`. Load it with `resume-context [--cwd <worktree>] <file>` in a new session, or `/resume-context` in place ([which applies](docs/skills.md)).
- **After compaction:** hooks restate the [authorization boundary](docs/hooks.md) and, in most repos, the [shipping authorization](#autonomous-shipping), and re-inject the loaded skills' `SKILL.md` paths, the plan file's path and recent prompts.
- **Summary steering:** `steer-compaction-summary.sh` asks the summary to end with a `Continuity` section. Its next-step heading tells the agent it may take a reversible step without asking. No hook enforces that limit or the restated boundary ([limits and rollback](docs/hooks.md)).

### When to use which

| Situation | Action |
|---|---|
| Unrelated new task | `/clear` |
| Resuming later | `/handoff` |
| Same task, same session | `/compact` if [these criteria](docs/handoff-nudge.md) hold, else `/handoff` into a fresh session |
| Auto-compact fires | Check that answers you gave earlier survived; hooks restore [only part](docs/hooks.md) |

### Threshold reference

- 150000 tokens (default): the absolute-token cap (`HANDOFF_NUDGE_ABS_CAP`). The handoff reminder fires at 40% of the context window, capped at 150000 tokens,
  because every turn past a 150000-token prefix on the largest context window pays to carry it.
- At 470000 tokens (`HANDOFF_NUDGE_BLOCK_AT`) a repeat reminder [blocks](docs/handoff-nudge.md).
- Auto-compact triggers near 83.5% (community-reported; `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`).
- `analyze-context` shows current token usage.

## Tests

Pytest covers the hooks and skill contracts.

```bash
./install-dev.sh   # from the main checkout's root: creates .venv, installs requirements-dev.txt, offers the pyright-lsp plugin (contributor only)
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py  # tests for your changes; CI runs the rest
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/  # Python
scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck          # shell
```

The `.venv` lives in the main checkout; `scripts/venv-run.sh` finds it from any worktree. To enable Python diagnostics, `./install-dev.sh` offers the `pyright-lsp` plugin ([why](docs/design-decisions/pyright-lsp-installed-per-contributor.md)). A local-scope install from the main checkout also applies in linked worktrees under `.claude/worktrees/`. The plugin needs `pyright-langserver` on the PATH that launches Claude Code, outside `.venv`:

- Prefer `pipx install pyright`. Otherwise `python3 -m pip install --user pyright`, on an interpreter that is not externally managed.
- Avoid `npm install -g pyright` where the npm prefix is root-owned.
- On WSL2, check that `which pyright-langserver` finds the Linux binary.

See [CONTRIBUTING.md](CONTRIBUTING.md#tests-and-lint) for test selection, parallelism and CI.

## Acknowledgments

Heavy reliance on official Anthropic documentation throughout: [Claude Code docs](https://code.claude.com/docs/en/), [permission modes reference](https://code.claude.com/docs/en/permission-modes), [auto-mode engineering deep dive](https://www.anthropic.com/engineering/claude-code-auto-mode), [skill best practices](https://code.claude.com/docs/en/skill-best-practices), and [Claude Code best practices](https://code.claude.com/docs/en/best-practices). Stow distribution pattern inspired by the GNU Stow community.

Bug reports and feature requests: [GitHub Issues](https://github.com/cordova-strategy/workflow-gates/issues). Security disclosures: see [SECURITY.md](./SECURITY.md).

## License

Released under the MIT License — see [LICENSE](./LICENSE).
