# Auto mode

Auto mode replaces per-action permission prompts with a background classifier
that evaluates each tool call before it runs, blocking anything irreversible,
destructive, or targeted outside your environment. See the
[engineering deep dive](https://www.anthropic.com/engineering/claude-code-auto-mode)
and the [permission modes reference](https://code.claude.com/docs/en/permission-modes)
for how the two-layer pipeline works. For the high-level overview of what this
repo adds on top, see the [README](../README.md#auto-mode).

## Requirements

- **Plan:** Available on every plan — this is feature eligibility, not
  which mode a session starts in (see "Activating" below for that). On Team
  and Enterprise, an Owner can turn availability off org-wide by setting
  `permissions.disableAutoMode` to `"disable"` in managed settings.
- **Model:** Auto mode requires a supported *session* model — the eligible set
  is provider-dependent, not plan-dependent (see the
  [permission modes reference](https://code.claude.com/docs/en/permission-modes)
  for the authoritative list). On the Anthropic API and Claude Platform on AWS,
  Opus 4.6+, Sonnet 4.6+, or Fable 5 qualify. On Amazon Bedrock, Google Cloud's
  Agent Platform, Microsoft Foundry, and the Claude apps gateway, only Sonnet
  5, Opus 4.7+, or Fable 5 qualify. Auto mode also anchors the session to one
  model for its entire lifetime — there's no plan-mode-to-execution switch the
  way `opusplan` provides, so `opusplan` itself isn't a valid session model for
  it. The `claude-auto` wrapper described below falls back to Sonnet, which
  auto mode accepts on every provider. It is useful for starting auto mode on
  a different model in one step or if you've set `opusplan` as your own
  default.
- **Claude Code:** a recent release — check `claude --version` against the
  [permission modes reference](https://code.claude.com/docs/en/permission-modes).

## Activating

On Pro, Max, and Team plans, in a terminal or the VS Code extension, auto
mode is Claude Code's built-in starting mode already — no activation step
needed — as of Claude Code v2.1.228 (macOS, Linux, WSL) or v2.1.233 (native
Windows). The first time the built-in default starts a session in auto mode,
Claude Code shows a one-time notice, not a prompt requiring acceptance. On an
older Claude Code version, an Enterprise plan, a Claude Console API key
account, `claude -p` / the Agent SDK, or another provider (Amazon Bedrock,
Google Cloud's Agent Platform, Microsoft Foundry, Claude Platform on AWS, the
Claude apps gateway), the built-in starting mode is still Manual; see the
"Which mode a session starts in" section of the
[permission modes reference](https://code.claude.com/docs/en/permission-modes)
for the full starting-mode precedence table.

Anthropic [announced](https://claude.com/blog/auto-mode-default-in-claude-code)
in Aug 2026 plans to make auto mode the built-in default on Enterprise, the
Claude API, and the cloud-provider surfaces listed above. It also plans to
stop charging for classifier calls on those surfaces. The announcement gives
no confirmed date. The [permission modes reference](https://code.claude.com/docs/en/permission-modes)
still documented the Manual starting mode on these surfaces as of 2026-09-18.

To pick a specific model in one step, or to start auto mode explicitly where
it isn't the built-in default, use the `claude-auto` wrapper shipped by this
repo:

```bash
claude-auto                           # start auto mode on Sonnet
claude-auto --model opus              # start auto mode on Opus
claude-auto "summarize the open PRs"  # positional prompt passes through
```

With no `--model`, `claude-auto` falls back to `ANTHROPIC_MODEL` or `sonnet`
regardless of whether your configured default was already eligible — pass
`--model` explicitly to control which model starts. `claude --permission-mode
auto` also works directly once your default is already a single eligible
model.

Where auto mode isn't the built-in default — Enterprise, a Claude Console API
key account, an older Claude Code version, or another provider — the overlay
cannot make auto mode your default. Start auto mode per session with
`claude --permission-mode auto` (see "Activating" above) or `claude-auto`.

The render checks `permissions.defaultMode` in `<config-dir>/settings.overlay.json`
against a fixed set. `<config-dir>` means `$CLAUDE_CONFIG_DIR` when set, else
`~/.claude`; see "What to put in `settings.overlay.json`" below. The
`ACCEPTED_DEFAULT_MODES_JSON` comment in `render-settings.sh` is the code-side
home for this set.

- Accepted: `default` and `plan`.
- Refused:
  - `auto`, because the shipped `ask-review-permissions.sh`'s reason text is untested under it.
  - `dontAsk`, because no live session has exercised it.
  - `acceptEdits` and `bypassPermissions`, outright.

```json
{
  "permissions": {
    "defaultMode": "plan"
  }
}
```

For `acceptEdits` and `bypassPermissions`, use per-session
`claude --permission-mode <mode>` or project-scope `.claude/settings.local.json`.
`docs/security-hardening.md` § "WebFetch domain allowlisting — considered and rejected" records how a `PreToolUse` hook's `ask` renders under `acceptEdits`, `bypassPermissions`, and `auto`.

`defaultMode` sets the *mode*, not the *model* — the session-model requirement
above still applies regardless of how auto mode is activated.

A `permissions.defaultMode` in the live `settings.json` is not carried forward.
Route by mode:

- `default` and `plan`: set in the overlay.
- `auto`: start a session with `claude --permission-mode auto` or `claude-auto`.
- `acceptEdits` and `bypassPermissions`: use the per-session or project-scope routes above.
- `dontAsk`: no route is documented, because no live session has exercised it.

## Hard-floor deny rules

`settings.base.json` in this repo ships a `permissions.deny` list, rendered
into `settings.json` by `render-settings.sh`. That rendered list runs
*before* the classifier and cannot be overridden by any `autoMode.allow`
entry. These close gaps the classifier's default block list doesn't cover:

| Rule | What it closes |
|---|---|
| `Bash(sudo *)`, `Bash(sudo)` | Privilege escalation — hard-blocks `sudo` regardless of permission mode |
| `Read(**/.env)`, `Read(**/.env.local)`, `Read(**/.env.local.*)`, `Read(**/.env.production)`, `Read(**/.env.production.*)`, `Read(**/.env.development)`, `Read(**/.env.development.*)`, `Read(**/.env.staging)`, `Read(**/.env.staging.*)`, `Read(**/.env.test)`, `Read(**/.env.test.*)` | Local secret reads — hard floors on the well-known secret-bearing variants; the classifier won't flag in-working-directory reads as exfiltration |
| `Read(**/credentials.json)`, `Read(**/.credentials.json)` | Cloud provider credential files (AWS CLI, GCP service accounts, etc.) |
| `Bash(brew install *)`, `Bash(brew tap *)`, `Bash(brew reinstall *)`, `Bash(gem install *)`, `Bash(cargo install *)`, `Bash(go install *)`, `Bash(gh extension install *)`, `Bash(mas install *)`, `Bash(pipx install *)`, `Bash(apt-get install *)`, `Bash(apt install *)`, `Bash(yum install *)`, `Bash(dnf install *)`, `Bash(apk add *)`, `Bash(zypper install *)` | Package installs — hard-blocked (unlike the soft-blocked `curl \| bash` rule, these can't be cleared by user intent) |
| `EnterPlanMode` | Agent-initiated plan mode entry — escalates downstream subagent dispatches to Opus regardless of `model:` pins; removes the tool from the session entirely rather than blocking a call pattern (human `Shift+Tab`/`/plan`/`defaultMode` paths unaffected) |
| `ScheduleWakeup` | Out-of-`/loop` wakeup scheduling used as a wait/poll mechanism while backgrounded work runs; removes the tool from the session entirely rather than blocking a call pattern (fixed-interval `/loop <interval> <prompt>` via `CronCreate` unaffected — see `docs/design-decisions.md` §49) |

The `deny-env-reads.sh` PreToolUse hook covers `.env.*` variants not listed
above. It allows the three conventional non-secret template suffixes
(`.env.example`, `.env.template`, `.env.sample`) while denying everything else,
including symlinks whose resolved target's basename matches a denied pattern.
`deny-network-installs.sh` covers the manager/verb shapes a flat literal
can't express — see the "network-install guard" section in
[`docs/security-hardening.md`](security-hardening.md).

These rules apply in all permission modes, not only auto mode.

Both the deny list and the hook registrations above live in the same
`settings.base.json`, and `render-settings.sh` merges them into
`settings.json` together. A missing render, or a failed first render, therefore
loses both protections at once. A failed later render leaves the previous
`settings.json` in place.

## What to put in `settings.overlay.json`

The classifier trusts only the working repo and its configured remotes by
default. `autoMode` is read only from user-scope `settings.json` — declaring
it in `<config-dir>/settings.local.json` (`<config-dir>` means
`$CLAUDE_CONFIG_DIR` when set, else `~/.claude`) is silently ignored. Add it
to `<config-dir>/settings.overlay.json` (gitignored) instead:
`render-settings.sh` merges this repo's tracked `settings.base.json` with
your overlay into the `settings.json` the classifier actually reads. After
editing the overlay, open a new shell or run
`~/.claude/scripts/render-settings.sh` (prefix it with
`CLAUDE_CONFIG_DIR=<config-dir>` for a non-default profile) — the classifier
reads only the rendered file, never the overlay directly.

The overlay's top-level keys are a closed set: `autoMode`, `env`,
`skillListingBudgetFraction`, and a `permissions` object carrying only
`defaultMode` (see "Activating" above). Any other top-level key, or a
`permissions` object carrying any other key, is refused outright rather than
silently dropped. Set a key outside that closed set that `settings.base.json`
does not define, such as `model` or `enabledPlugins`, with `/config` or by
editing `<config-dir>/settings.json`, where it carries forward. A key that
`settings.base.json` defines, such as `hooks`, `statusLine`, or
`skillOverrides`, is reverted on the next render (see "What a render does with
each key" below). A personal hook can live in a project's
`.claude/settings.local.json` or in a plugin's `hooks/hooks.json`, while
`statusLine` and `skillOverrides` have no user-scope home.
The render replaces a `settings.json` it cannot read as one JSON object, so
after a hand edit, and before the next render (`docs/scripts.md`'s
`ensure-settings-render.sh` entry says when one runs), confirm that
`jq -e -s 'length == 1 and (.[0] | type) == "object"' <config-dir>/settings.json`
exits 0.

An `autoMode` value must be a JSON object and `skillListingBudgetFraction` a
finite JSON number. The render refuses any other type, and leaves the previous
`settings.json` in place. An overlay that is a symlink which does not resolve
is refused the same way, rather than read as no overlay.

The render checks only `autoMode`'s own type. A wrongly typed value inside it
reaches `settings.json` unchecked, and how Claude Code handles one is
unverified.

An `env` key must be one of the exact names the render allows, each with a
string value: `ANTHROPIC_MODEL`, `CLAUDE_CODE_EFFORT_LEVEL`, and the telemetry
variables listed under "Telemetry and external traffic" in
[`docs/security-hardening.md`](security-hardening.md). The render refuses any
other name and its message names the allowed set. Export any other variable
from your shell profile before launching `claude`.
For a credential, see `docs/security-hardening.md` § "Audit checklist".

What a render does with each key:

- `permissions`, `hooks`, `statusLine`, and `skillOverrides` come from
  `settings.base.json` alone.
- `autoMode`, `env`, and `skillListingBudgetFraction` come from the overlay
  alone, so deleting one from the overlay clears it on the next render. The
  exception is `env.CLAUDE_CODE_EFFORT_LEVEL` and `env.ANTHROPIC_MODEL`, which
  carry forward as described below.
- `permissions.defaultMode` is the one nested exception to base's ownership of
  `permissions`. An overlay value, checked against the `default`/`plan` set
  documented above, replaces base's. With no overlay value, the render keeps
  whatever `settings.base.json` sets.
- The render refuses when `settings.base.json` sets `autoMode`, `env`, or
  `skillListingBudgetFraction` and the overlay does not set the same
  top-level key. Any previous `settings.json` stays in place. A profile with
  none stays without one. No base change reaches that profile until base
  drops the key or the overlay sets it. For what that costs, see
  `docs/security-hardening.md` § "Limitations".
- The render refuses to run as root when root does not own the config dir, and
  prints a message.
- Every other top-level key that neither file defines carries forward from the
  live `settings.json` unchanged, so a Claude Code write such as `/config` or
  `/theme` survives.
- Carry-forward reads the live `settings.json` only when the render can read it
  as one JSON object. An empty, unparseable, unreadable, or non-object file is
  replaced with base plus overlay alone, and the render prints one stderr
  warning that names the file but none of the lost keys. A missing or dangling
  file gets no warning.
- A top-level key that `settings.base.json` defines, today `attribution`,
  `disableArtifact`, `disableWorkflows`, and `syncClaudeAiSkills`, takes
  base's value, so a live edit to it is reverted without a message.
  Removing one of those keys from `settings.base.json` does not clear it from
  a profile that already rendered, because the next render carries the last
  rendered value forward.
- An edit under `hooks`, `statusLine`, or `skillOverrides` is reverted without
  a message, because the disclosure does not look inside those keys. Whether
  `/statusline` writes `statusLine` at user scope is unverified. If it does,
  the next render reverts that write too.
- An in-app edit to `autoMode`, including `claude auto-mode reset`, is
  reverted on the next render whether or not the overlay carries `autoMode`.
- A render that changes the file names on stderr each key it carried forward
  and each top-level key, `permissions` entry, and `env` key it dropped.
  When the whole `env` object is dropped, the line names `env` once, not each
  key in it. It also names each overlay `env` key and each other overlay key
  it applied or changed, and the `permissions.defaultMode` value when the
  overlay sets one. The line names its config directory when that directory
  is not `~/.claude`.
- Top-level keys and `env` keys are named by key only, never by value. A
  dropped `permissions` entry prints its rule text, which lets you recover a
  dropped rule. The scripts in this repo print that text to stderr and never
  write it to a file, but a caller's own logging may collect it.
- The render keeps no backup of the prior `settings.json`, so that stderr line
  is the only record of a drop. Only the render that makes the change prints
  it, so a drop has no record when nobody reads that render's stderr.

Removing `env.CLAUDE_CODE_EFFORT_LEVEL` or `env.ANTHROPIC_MODEL` from the
overlay does not remove either from the rendered `settings.json`.
`render-settings.sh` re-applies whichever of those paths the prior render
already carried, unless the overlay sets that path. The reason is that
`/effort` and `/config` are assumed to write them directly into the live file
(unverified). To clear one, edit or delete the value directly in
`~/.claude/settings.json` (or re-run `/effort`) and re-render.

Create `settings.overlay.json` with `umask 077` in effect, or run `chmod 600`
on it immediately after creation, rather than relying on your editor's or
shell's default permissions. A freshly created overlay is only as private as
the permissions your editor or shell redirect left it with until the next
render. `render-settings.sh` tightens the overlay, or the file it links to, to
mode 600, but only at render time.

```json
{
  "autoMode": {
    "environment": [
      "$defaults",
      "Organization: <org name>. Primary use: <use case, e.g. software development, security consulting>.",
      "Source control: github.com — only repos this developer is a collaborator on. Do not push to other organizations.",
      "Trusted domains: <domains your work regularly reaches, e.g. supabase.com, vercel.com, api.example.com>",
      "Additional context: <regulated industry, multi-tenant infrastructure, compliance constraints if any>"
    ]
  }
}
```

`"$defaults"` splices in the built-in trust list at that position. Omit it only
if you intend to replace the defaults entirely — doing so silently drops all
built-in block rules including force-push and `curl | bash` protection. See the
[danger note in the config reference](https://code.claude.com/docs/en/auto-mode-config#override-the-block-and-allow-rules).

Keep project names, internal hostnames, and private domain names in
`settings.overlay.json`. Do not put them in the tracked `settings.base.json`.

Start minimal and expand reactively: run `claude auto-mode config` to see your
effective config, and check `/permissions → Recently denied` after the first
few sessions to find legitimate operations the classifier is blocking.

## Broad allow rules drop in auto mode

When auto mode activates, Claude Code silently drops `permissions.allow` rules
that grant arbitrary code execution:

- Blanket wildcards: `Bash(*)`, `PowerShell(*)`
- Wildcarded interpreters: `Bash(python3:*)`, `Bash(node:*)`, and similar
- Package-manager run commands

Check your `settings.local.json` for entries matching these patterns — those
operations will route to the classifier instead of auto-approving. Narrow rules
like `Bash(npm test)` carry over unchanged. Dropped rules are restored when you
leave auto mode.

## Subagent delegation under auto mode

Auto mode anchors the session to one model for its entire lifetime — there is
no plan-mode-to-execution model switch the way `opusplan` provides. Every
subagent that *inherits* the parent model runs on whatever that anchor model
is.

Subagent model resolution follows this **requested** order, current since
Claude Code v2.1.251 — not a guarantee outside auto mode's own resolution
path either; see "Subagent delegation under plan mode" below for the
measured mechanism and its falsification test.

1. The `model` parameter on the `Agent` dispatch
2. The `model:` frontmatter in the agent's definition file
3. `CLAUDE_CODE_SUBAGENT_MODEL` environment variable (global override)
4. The parent / main-conversation model (inherited)

This repo ships a same-named override, `claude/.claude/agents/Explore.md`,
which replaces the built-in `Explore` before resolution applies at all —
see "Subagent delegation under plan mode" below for how its pin holds up
under measurement.

The routinely-dispatched built-in and repo-shipped subagents' `model:`
pins are requests competing with resolution step 4 (parent inheritance) —
treat the table below as what each agent *asks for*:

| Agent | Requested model | Why |
|---|---|---|
| `Explore` | Sonnet | `claude/.claude/agents/Explore.md` override |
| `staff-*`, `ciso-reviewer` | Sonnet | `model: sonnet` frontmatter in `~/.claude/agents/` |
| `code-writer` | Sonnet | `model: sonnet` frontmatter |
| `plan-architect` | Opus | `model: opus` frontmatter + explicit `model: "opus"` param from its dispatching caller |
| `general-purpose` | **Inherited from parent** | No model of its own — falls through to the parent |

If the session is anchored to Opus (`claude-auto --model opus`, or a
manual Shift+Tab into auto mode from an Opus session), dispatching
`general-purpose` without an explicit model runs that work on Opus — roughly
5x the per-token cost of Sonnet. Pass an explicit `model: sonnet` on the
`Agent` dispatch to request Sonnet instead; the per-dispatch `model`
parameter is a request that competes with parent inheritance, not a
guaranteed override.

Since a session cannot reliably tell whether it is in auto mode, or which
model that session is anchored to, treat this as unconditional: always
dispatch `general-purpose` with an explicit `model`. See the Model Routing
section of the global `CLAUDE.md`.

Do **not** reach for `CLAUDE_CODE_SUBAGENT_MODEL` to solve this. It is the
env var, which ranks below frontmatter. It leaves an agent with its own
`model:` frontmatter pin (like the `staff-*` reviewers' Sonnet pin)
untouched. It still overrides every unpinned built-in's model (like
`general-purpose`, which otherwise only inherits from the parent). The
per-dispatch `model` parameter is the targeted instrument; the env var is
a blunt global hammer that reaches every unpinned dispatch.

## Subagent delegation under plan mode

Plan mode is a separate axis from auto mode — a session can be in plan mode
whether or not it is anchored via `--model auto`, and the two combine
independently. Plan mode forces subagent dispatches to Opus regardless of a
`model:` frontmatter pin or an explicit `model` param on the `Agent`
dispatch, independent of the parent's own model, not just correlated with
it — measured and falsification-tested; see
[`case-studies/plan-mode-model-resolution.md`](case-studies/plan-mode-model-resolution.md)
(lines 54 and 56 for the re-scan methodology) for the counts, full
investigation, primary-source citations, and rejected mitigations
(`ExitPlanMode` timing, `CLAUDE_CODE_DISABLE_EXPLORE_PLAN_AGENTS`).

No instruction-layer mitigation is known. Pass an explicit `model` on every
dispatch anyway (see the global `CLAUDE.md`'s Model Routing section) — it
costs nothing, even though it won't change the outcome in plan mode. See
the case study's "Rejected mitigations" section for the two real
(non-instruction-layer) levers.

## Inspection and tuning

```bash
claude auto-mode defaults   # print built-in environment, allow, and soft_deny rules
claude auto-mode config     # print effective config with your settings applied
claude auto-mode critique   # get AI feedback on your custom rules
```
