# Skill reference

Full descriptions for skills, slash commands, and project-scoped plugins in this repo. For the pipeline overview, see the [README](../README.md#workflow).

## Skills (slash commands)

- **`/plan-it`** — produce an implementation plan in `.claude/plans/<topic-slug>.md` through discovery, codebase exploration, clarifying questions, and architecture design; hands off to `/plan-review`.
- **`/plan-review`** — review implementation plans before presenting, with domain-specific reviewer roles.
- **`/code-review`** — principal engineer code review checklist with ripple-effect triage and domain-specific audits (backend, frontend, security, infrastructure, data).
- **`/ready-for-review`** — pre-handoff gate: verifies tests/lint/typecheck, runs `/code-review` against the cumulative PR-vs-base diff (its base is a stack base the engineer names, else an existing PR's base, else the default branch), and authors or syncs the PR description (via `/pr-description`); required before `git push` on a branch with an open PR.
- **`/pr-description`** — own a PR body end to end. With no open PR it drafts one to an authoring standard and reports a file path for `/ready-for-review` to create the PR from; with a PR open it verifies the existing body against branch state. Both modes run the same reader-coherence pass, content-claim verification, and coordination-step preservation, and deliver the body as a file rather than a shell argument. Dispatched from `/ready-for-review` step 5 and the `/handoff` pre-write checklist; also runs standalone. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/post-merge`** — after a PR merges, report the merge, any work it left out, what the plan or a resumed handoff records as still to merge, the session's follow-ups and one recommendation. It then runs `/respond-pr`, which handles the comments still open on the engineer's own PR, with any fix in a new PR, and only lists them on another PR. When the plan has a `Series:` list in the fixed format that names the merged PR's branch, `plan_series.py` looks up on GitHub which PR is next. `merge-watch.sh`'s line for a merged PR sends the session here, and the engineer can also type it. A PR on a host other than `github.com` gets no report. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/review-permissions`** — security audit of `permissions.allow` rules against a structured checklist.
- **`/respond-pr`** — fetch and address PR review comments, with `[Claude Code]` attribution on all replies. It takes a PR number or URL, or else the current branch's PR. On a merged PR, the changes the comments call for go into one new PR. It only lists the comments still unanswered on a PR that someone else wrote and that had merged before the run, and on an unmerged PR that is not the checked-out branch's. Whose comments it acts on is not limited: see [`SECURITY.md` § "Out of scope"](../SECURITY.md#out-of-scope).
- **`/review-pr`** — review a PR, yours or someone else's: passive-execution audit before checkout, `/plan-review` (when a plan is linked) and `/code-review` under a no-fix/no-marker override, and a post only on explicit human approval. The completion-marker post gate is in `docs/hooks.md`'s `require-respond-pr.sh` entry.
- **`/subagent-delegation`** — when to dispatch work to a subagent rather than running it inline: the two-test gate (output test, judgment test), which subagent fits which case (`Explore` / `general-purpose` for codebase discovery, `code-writer` for implementation work), and what stays inline (check suites, Edit/Write, single targeted reads, content you must reason over line by line). Auto-triggers on the relevant dispatch decisions; the rationale (parent context is re-read every turn) lives in the skill body, not the description.
- **`/branch-management`** — naming conventions (`<TICKET-ID>/<topic-slug>` for ticketed projects, `<topic-slug>` alone otherwise), anti-patterns to reject (tracker `<user>/` defaults), branching from a fresh default-branch tip, and anchoring the session in the branch's worktree.
- **`/git-feature-branch-sync`** — decision framework for keeping a feature branch current with its base (the default branch, a stack base, or an open PR's other base): when to rebase-and-force-push vs merge-in, and how to force-push safely (`--force-with-lease` vs `--force-if-includes`).
- **`/git-state-safety`** — safely inspecting other branches when the working tree is in a fragile state (mid-merge, mid-rebase, mid-cherry-pick), avoiding the silently-corrupted-index failure mode where a diagnostic `git checkout <ref> -- <path>` overwrites a partially-resolved merge, and recovering from bad merges that were already committed.
- **`/test-evaluation`** — audit guidance for evaluating existing test suites.
- **`/config-environments`** — designing configuration that differs across environments (dev, staging, production): env var naming, credential isolation, secrets provisioning, and the anti-patterns that reintroduce tight coupling.
- **`/ai-instruction-and-memory-files`** — Claude Code auto-memory and the review discipline for AI instruction files: which surface a rule belongs in, length targets, the per-line behavior test, duplication rules, and MEMORY.md index format. Loading mechanics and the `@AGENTS.md` import pattern live in `claude/.claude/rules/claude-md-conventions.md`.
- **`/verify-sources`** — when researching a library, API, or architecture/design decision, or when acting on a documentation claim from a subagent, blog post, or other secondary source, confirm it at the official docs or spec directly.
- **`/handoff`** — write a structured cross-session handoff file at `<config-dir>/handoffs/<slug>-handoff.md` (`<config-dir>` means `$CLAUDE_CONFIG_DIR` when set, else `~/.claude`) capturing goal, status, task list, next step, modified files, active markers, open questions, and the resume incantation. Resumed via `resume-context <path>`, which moves the file to a temp path and launches a new session with it loaded, or inside the current session via `/resume-context` — see that entry for when each applies. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only` — see [Skills available by name](#skills-available-by-name-no-description-budget-cost).
- **`/brief`** — write a cold-start task briefing at `<config-dir>/briefs/<slug>-task.md` for a fresh session to pick up known, well-scoped work (abandoned PR, surfaced follow-up, settled-scope ticket) — covers goal, scope, anchors, current state, decisions to make, steps to ship, out of scope. Distinct from `/handoff`, which captures mid-flight session state; `/brief` is for work the current session is *not* going to do. Resumed the same way, via `resume-context <path>` or `/resume-context`. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/resume-context`** — load a pending `/handoff` or `/brief` file into the current session, after `/clear` or in a new session started in the file's worktree. This entry is the canonical home for which resume route applies. The route is a lookup on two inputs: the directory the file's own resume command names, compared with the worktree of the session that would resume it, and whether the file's name is one the slash form accepts and does not start with an `@`. The announce message adds a third input: the directory `/clear` would start the next session in must pass the same lookup. `handoff/SKILL.md` §7 and `brief/SKILL.md` §7.5 set that directory to where the resumed session starts, so the lookup answers whether the worktree changes. A step that creates a worktree is routed by the existing directory it is created from.
  - The **slash** `/resume-context [<slug> | <file name> | <absolute path>]` applies when the file's name is one the slash form accepts, the name does not start with an `@`, and either of these cases holds (the announced slash form also needs the directory `/clear` would start the next session in to fall under one of them):
    - A session in a linked worktree reads a file naming that worktree's root as its `--cwd`.
    - A session outside any linked worktree reads a file naming no `--cwd`.

    The harness runs `resume-context-same-session.sh` with the typed argument before the model reads the skill. The script loads the file only when it matches the worktree named in the file's own text, and otherwise prints the shell command to run instead. With no argument in a linked worktree it loads a unique file under 7 days old that names this worktree, and lists up to 5 candidates otherwise. The announced slash form is the no-argument command for a handoff written in a linked worktree. Elsewhere, such as a main checkout, a no-argument run only lists candidates, so the announced slash form takes the file name as the argument. The announced slash form takes the file name for every brief.
  - The **shell** `resume-context [--cwd <dir>] <path>` applies in every other case:
    - A file naming another directory.
    - A linked session whose file names no usable `--cwd`.
    - A session outside any linked worktree whose file names any directory (its own included).
    - A session whose worktree cannot be determined.
    - A file whose name the slash form refuses (nested, dot-led, dash-led, or not a regular file).
    - A file whose name starts with an `@` (the hook withholds the slash form there although the script accepts it).

    Run it in a new terminal on the machine that holds the file. It moves the file to a temp path and starts a new `claude` process with it loaded into the system prompt.
  - The slash path loads the file into the conversation, not the system prompt, so a later auto-compaction can summarize it. The shell path keeps it in the system prompt.
  - A worktree entered mid-session with `EnterWorktree` and then `/clear`ed reloads that worktree's `CLAUDE.md` but keeps project hooks bound to the launch directory (observed in one probe run, Claude Code version not recorded), so a resume that needs the other worktree's hooks should use the shell path.
  - To keep the file in the system prompt, or to get the worktree's own hooks after an `EnterWorktree`, run the shell route by hand instead: `resume-context --cwd <this worktree> <path>`, or `resume-context <path>` for a session outside any linked worktree.
  - The announce message after a `/handoff` or `/brief` write applies this lookup (`_lib_resume_context_verdict` in `claude/.claude/hooks/_resume-continuity-lib.sh`) and names only the route that applies (the third input included), with its command alone on its own line in single backticks. Because the engineer runs a handoff's slash route after `/clear`, the announce names it only when the directory `/clear` would start the next session in passes the same lookup. A brief's announce applies the same condition by design, although a brief's slash route can also run in a new session. The hook takes that directory to be the worktree the session holds an `EnterWorktree` binding to, or else the directory the session started in, so a session that reached its worktree by `cd` alone gets the shell route, although the lookup on the session's own worktree alone says slash. The post-/clear cases where the hook picks the shell route for a file the slash script would load are listed under Known gaps in the `announce-resume-command.sh` header. The other such cases, and the gaps of its no-argument command, are listed in the `announce-resume-command.sh` entry of [`docs/hooks.md`](hooks.md).
  - Whether to write a handoff at all, or `/compact` instead, is a separate judgment, covered in [`docs/handoff-nudge.md`](handoff-nudge.md) "Compaction as an alternative to /handoff".
  - Hidden from the model with `skillOverrides: user-invocable-only` and `disable-model-invocation: true`, so, with the override and the flag unmodified, a chat request to resume does not start the skill, only a typed `/resume-context` does, and the argument of its injected run is the text the engineer typed. Script details are in the `resume-context-same-session.sh` entry of [`docs/scripts.md`](scripts.md), whose residuals list the known exceptions and cover the model running the script itself through Bash. A second bare `/resume-context` in a conversation is a new run, which loads or lists as described above. When Claude Code aborts or times out a typed `/resume-context`, the same `docs/scripts.md` entry gives the recovery.
- **`/read-docx-comments`** — extract comments from `.docx` files with anchored text context. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/transcript-analysis`** — reference guidance for the `transcript-analysis.py` toolkit: which subcommand answers which analysis question, how to read `fail-seq` convergence-vs-thrashing output, and the measurement caveats. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/transcript-narrative`** — workflow for producing a narrative case study / annotated timeline from Claude Code session transcripts: verbatim prompts bucketed into phases, quantitative appendix from `transcript-analysis`, and extracted lessons. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/error-mode-analysis`** — signal-bucketed error-mode report for a delivered body of multi-session AI-assisted work: composes `transcript-narrative` and `transcript-analysis`, adds PR review comments as a second data source, buckets each failure by which pipeline layer caught it, and splits output into a private, project-identifying report and a de-identified public lessons doc. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/error-handling`** — eight-principle error-handling standard: single code namespace, RFC 9457–derived envelope, developer-only message fields, and call-site anti-patterns. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/tighten-prose`** — rewrite prose for clarity and concision (short sentences, active voice, one idea per sentence, consistent terminology) without dropping or softening any fact, number, decision, or hedge; carve-outs bar structural change (splitting, reordering, shortening) around a hedge, quantifier, negation, or conditional, and exclude coordination/security/reviewer-action sentences from rewriting entirely. Operates on a drafted PR body, handoff note, or literal input text by default; rewrites durable in-repo content only when the invocation names it, and never edits a plan file in place. Distinct from `comment-discipline-reviewer`, which decides whether durable content earns its place and names each site rather than rewriting it. Dispatched by `/pr-description`'s prose-tightening pass; also invocable standalone. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/memory-store-audit`** — migrate-verify-delete workflow for auditing the machine's Claude Code auto-memory stores: inventory each store, classify every file inline in the skill's own session against `ai-instruction-and-memory-files`' routing table and anti-duplication heuristic (verdicts: migrate / delete on contact / keep / file as issue / remove), migrate or file what earns it before deleting anything, and quarantine approved deletions rather than erase them — each migration, filing, and quarantine gated by its own live `AskUserQuestion`. Nudged by `nudge-memory-store-audit.sh` once the stores' total size passes a count-scaled threshold; see [`docs/memory-audit-nudge.md`](memory-audit-nudge.md). Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/measure-check-output`** — two-half procedure for grounding a harness-truncation or check-suite-size claim in a measured, dated figure: re-probe the Bash-tool output-truncation threshold and preview size by bisection, then measure a project's own documented check commands against that threshold via two single-purpose Bash calls per command, so no raw suite output enters context. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/review-loop-cost-audit`** — decompose why a branch's review loop cost what it did and ran as many rounds as it did, by where the cost concentrated and what triggered each expensive round. A corpus-wide sweep ranks candidates; a single-branch deep audit reports shares, causes, and cheaper levers. The post-freeze flags (stuck loop, plan-grinding, gate-denial churn) are among several. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/period-cost-report`** — report one Claude Code account's per-PR and per-review spend for an inclusive UTC date range as Slack mrkdwn, for the one project owner that account works for. Runs `transcript-analysis.py period-cost`, holds before presenting on the notices that need an engineer decision, and has the engineer confirm the repositories, the channel, and the account before anything is pasted. Reference: `docs/transcript-analysis-cost-over-time.md` § "period-cost". Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/repo-relocation`** — walk one machine through relocating the live claude-config checkout: the checks before the move and the path-keyed-state notice, optional branch-records archive setup, import of a peer clone's worktrees, the move, and the after-move checks. It hands every relocate command to the engineer as an exact command for a plain terminal with every Claude Code session quit. Reference: [`docs/repo-relocation.md`](repo-relocation.md). Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/correction-labels`** — label the exchanges that `transcript-analysis.py correction-candidates` extracted, so the engineer can see what they did in reply to agents and which replies may point at a problem in an agent's message. One pass over every machine's candidate files on one machine: read-only `Explore` subagents label batches of lines by the skill's own labeler rules, and `transcript-analysis.py correction-labels` plans the batches, validates the labels and prints act counts, pages of leads and a small blind check. An armed data-file read guard stops it. Reference: `docs/transcript-analysis-corrections.md` § "correction-labels". Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.
- **`/rules-from-corrections`** — turn what the engineer keeps correcting or repeating to agents into written rules. It reads the sessions of the repository you run it in, on the active account, takes a number of days back (default 28) and extra checkout paths, and applies only the drafts the engineer accepts. Model-invocable by exact name; description excluded from the listing budget via `skillOverrides: name-only`.

Unlike the fifteen workflow-utility name-only skills (brief, handoff, read-docx-comments, pr-description, transcript-analysis, transcript-narrative, error-mode-analysis, tighten-prose, measure-check-output, review-loop-cost-audit, period-cost-report, correction-labels, repo-relocation, post-merge, rules-from-corrections), six other categories of name-only skill exist:

- **Knowledge-domain skills** (`error-handling`, `test-conventions`, `sql-query-conventions`, `feature-flags`, `durable-text`) — reached by name from the review skills. Reviewer agents reach the first four by `Read`, and the agents that write or review comments and durable docs preload `durable-text` through `skills:`. The first three are name-only because their trigger surfaces are too broad to scope reliably, and `durable-text` is name-only for the same reason. `feature-flags` is name-only for a different reason: every realistic arrival moment is already covered by an in-budget skill, a reviewer agent, or a path-scoped rule that can name it.
- **Debugging playbook** (`root-cause-analysis`) — invoke-only, no TRIGGER blocks, consulted by name during investigation planning.
- **Dispatcher-reached reviewer** (`agent-review`) — carries TRIGGER blocks (graceful-degradation insurance on pre-v2.1.129 clients) but is always reached by name from `/code-review`, never by description auto-trigger.
- **Periodic-audit workflow** (`memory-store-audit`) — carries TRIGGER blocks so its `DO NOT TRIGGER` clause can name `ai-instruction-and-memory-files` explicitly and keep the two skills' surfaces distinct at a glance.
- **User-invocable pipeline** (`review-pr`) — fits none of the other categories: it is invoked directly by the operator via `/review-pr`, not dispatched from another skill, and carries no TRIGGER blocks.
- **Plugin-scoped** (`skill-review`, plugin `skill-management`) — exempt from `skillOverrides` entirely; see note below the table.

Each skill lives in `claude-skills/skills/<skill-name>/SKILL.md`. A skill directory may also contain co-located auxiliary files — see architecture notes below for the two distinct roles they play. Skills that primarily apply to this repo's own workflow (editing SKILL.md files, authoring hooks) live as project-scoped plugins instead — see [Project-scoped plugins](#project-scoped-plugins) below.

## Skills available by name (no description budget cost)

24 skills in this repo use `skillOverrides: name-only` — the model can invoke them when referenced by name in conversation, but their descriptions are excluded from the always-loaded listing budget. These skills are also slash-invocable directly. Requires Claude Code **v2.1.129+**; on older Claude Code versions (pre-v2.1.129) the override is silently ignored and these skills fall back to `on` (description loaded). Sixteen skills carry no TRIGGER blocks: fourteen of the fifteen workflow utilities — all but `transcript-analysis` — one debugging playbook, and one user-invocable pipeline skill.

The other eight carry TRIGGER blocks and may fire via description match on older versions:

- `transcript-analysis`
- the five knowledge-domain skills
- one dispatcher-reached reviewer skill
- one periodic-audit workflow skill

| Skill | Role |
|---|---|
| `/brief` | Cold-start task briefing for a fresh session to pick up well-scoped work |
| `/handoff` | Cross-session handoff file capturing mid-flight session state |
| `/pr-description` | PR-body authoring and accuracy sync; dispatched from `/ready-for-review` and the `/handoff` pre-write checklist |
| `/post-merge` | Report after a PR merges, then handle the comments still open on your own PR, with any fix in a new PR, or only list them on another PR |
| `/rules-from-corrections` | Drafts rules from the engineer's typed prompts and applies the ones they accept |
| `/read-docx-comments` | Extract comments from `.docx` files (Google Docs / Word feedback) |
| `/transcript-analysis` | Reference guide for the `transcript-analysis.py` toolkit |
| `/transcript-narrative` | Narrative case study / annotated timeline from session transcripts: verbatim prompts, phase buckets, quantitative appendix, extracted lessons |
| `/error-mode-analysis` | Signal-bucketed error-mode report for a delivered body of work: composes the two transcript skills, adds PR review comments, buckets by detection layer, splits into private/de-identified artifacts |
| `/tighten-prose` | Rewrite drafted prose for clarity and concision without dropping or softening any fact; dispatched by `/pr-description`'s prose-tightening pass. Durable docs only when named; plan files inline-only. Distinct from `comment-discipline-reviewer`, which flags durable in-repo prose rather than rewriting it |
| `/measure-check-output` | Two-half procedure to ground a harness-truncation or check-suite-size figure: re-probe the Bash-tool truncation threshold, then measure a project's own documented check commands against it |
| `/review-loop-cost-audit` | Decompose why a branch's review loop cost what it did, by where the dollars concentrated and what triggered each expensive round: corpus-wide sweep ranks candidates, single-branch deep audit reports shares, causes, and cheaper levers |
| `/period-cost-report` | One account's per-PR and per-review spend for a UTC date range as Slack mrkdwn, for the one project owner the account works for; checks the notices and confirms repositories, channel, and account before the engineer pastes |
| `/correction-labels` | Labels the exchanges `correction-candidates` extracted, across every machine's files in one pass: act counts, pages of leads that point at a problem in an agent's message, and a small blind check |
| `/repo-relocation` | Ordered per-machine checklist for relocating the live claude-config checkout: checks before and after each step, optional archive setup, peer-clone import, hand-over of the plain-terminal move, and after-move account checks |
| `/error-handling` | Canonical error-handling standard: code namespace, RFC 9457–derived envelope, developer-only message fields, call-site anti-patterns |
| `/test-conventions` | Test authoring conventions: pyramid shape, fixture design, naming, regression-test intent; reached by name from code-review and by Read from reviewer agents |
| `/sql-query-conventions` | Read-path SQL conventions: explicit limits, N+1 avoidance, explicit column selection; reached by name from code-review and by Read from reviewer agents |
| `/feature-flags` | Deploy-time-vs-runtime toggle layering: which layer a toggle belongs at, and whether a flag platform is warranted; reached by name from `config-environments`, a Terraform rule clause, and two reviewer-agent pointers |
| `/durable-text` | Rules for code comments and durable in-repo docs; preloaded through `skills:` by the agents that write or review them, and loaded by name from `/code-review` |
| `/agent-review` | Reviewer audit for agent files (frontmatter, triggers, voice, length); dispatched by `/code-review`, never description-auto-triggered |
| `/root-cause-analysis` | Debugging and root-cause investigation playbook: symptom-first, tool-ingestion verification, asymmetry capture, entity-level data pull, incident confirmation before shipping |
| `/memory-store-audit` | Migrate-verify-delete workflow for auditing the machine's auto-memory stores; nudged by `nudge-memory-store-audit.sh` once the stores' total size passes a count-scaled threshold |
| `/review-pr` | Standardized review of a PR, yours or someone else's: acquire PR context, audit for passive-execution risk before checkout, run `/plan-review` and `/code-review` under a no-fix/no-marker override, and post only on explicit approval; the reviewer-side mirror of `/respond-pr` |

**Note on `/skill-review`:** `skill-review` lives in the `skill-management` plugin (`plugins/skill-management/`). Plugin skills are categorically exempt from `skillOverrides` — neither a bare key nor a qualified `plugin:skill` key takes effect (see [Override skill visibility from settings](https://code.claude.com/docs/en/skills#override-skill-visibility-from-settings)). Instead, its description is minimized (TRIGGER/DO-NOT-TRIGGER blocks stripped — always-loaded permanent cost with zero routing value since the skill is dispatched by name from `/code-review` and the `require-skill-review` hook, never by description auto-trigger) and `user-invocable: false` is kept.

The `skillOverrides` setting controls skill visibility from settings rather than frontmatter. The four values (Claude Code v2.1.129+):

| Override value | Listed to model | Model can invoke | Description in budget | In `/` menu |
|---|---|---|---|---|
| `on` (default) | name + description | yes (auto-triggers) | yes | yes |
| `name-only` | name only | yes, by name | no | yes |
| `user-invocable-only` | hidden | no | no | yes |
| `off` | hidden | no | no | no |

Source: [Claude Code settings — skillOverrides](https://code.claude.com/docs/en/settings) · [Override skill visibility from settings](https://code.claude.com/docs/en/skills#override-skill-visibility-from-settings).

`resume-context` is the repo's one `user-invocable-only` skill, and it also carries `disable-model-invocation: true` (see its [entry](#skills-slash-commands)).

| Skill | Role |
|---|---|
| `/resume-context` | Load a pending handoff or brief into the current session when it belongs to this worktree; otherwise prints the shell `resume-context` command |

`correction-labels` stays `name-only` rather than `user-invocable-only`, because the model should find it by name when the engineer asks to label candidate files, as it finds the other transcript-tool workflows. `user-invocable-only` is the precedent for a skill the model must never start, and `resume-context` has that reason.

Note: `skillOverrides` does not apply to plugin skills — plugin visibility is managed via the `/plugin` command and `enabledPlugins` in settings.json.

For a plugin skill that never needs model-initiated invocation, `disable-model-invocation: true` in its own `SKILL.md` frontmatter is a real fix instead. Unlike `skillOverrides`, it is read directly from the file, so it applies to plugin skills too. `issue-triage` uses this: it is human-invoked only via `/issue-triage`, so its description is fully excluded from the listing budget. `skill-review` can't take the same fix, because `/code-review` and the `require-skill-review` hook dispatch it by name — `disable-model-invocation: true` would block that dispatch too, which is why it keeps the minimized, always-counted description described above instead.

## Bundled skills disabled by default

Claude Code ships a set of bundled skills alongside its custom-skill support. Ten bundled skills are disabled in this repo's `settings.base.json` via `skillOverrides: "off"`, and two (`/loop`, `/simplify`) are set to `name-only` — invokable by name with no description-budget cost. The reason in each case is either redundancy with a more capable repo-specific skill or low utility relative to the description-budget cost. All skill descriptions contribute to the `skillListingBudgetFraction` context allocation; `/doctor` reports a warning when the budget overflows and descriptions are dropped. The disabled skills freed budget for the always-relevant `user-invocable: false` skills that auto-trigger during the engineering workflow.

Two bundled skills are name-only instead of fully disabled — they are available via `/loop` and `/simplify` (or by name from conversation), with descriptions excluded from the listing budget.

| Bundled skill | Why name-only (kept invokable) |
|---|---|
| `/loop` | Recurring-interval task automation. Occasionally useful on demand; not part of this repo's review-pipeline workflow, so the description stays out of budget. Fixed-interval invocation (`/loop <interval> <prompt>`) works normally. The self-paced no-interval mode is degraded because `ScheduleWakeup` is denied in `permissions.deny` (`docs/design-decisions.md` §49). |
| `/simplify` | Code simplification. Occasionally useful on demand; `/code-review` covers routine simplification via specialist routing, so the description stays out of budget. |

| Bundled skill | Why disabled |
|---|---|
| `/claude-api` | Only relevant when building Claude API / Anthropic SDK apps. Out of scope for this repo's tooling work. |
| `/fewer-permission-prompts` | One-time setup utility; rarely fires in established sessions. |
| `/init` | One-time setup; CLAUDE.md is already established, and `/init` advice may conflict with repo conventions. |
| `/keybindings-help` | One-time setup utility; rarely fires in established sessions. |
| `/review` | "Review a PR" — superseded by `/code-review` (specialist reviewer routing) and `/ultrareview`. |
| `/run` | Launches and drives "this project's app" — claude-config is dotfiles, no app to drive. Out of scope. |
| `/schedule` | Cron-scheduled remote agents (routines). Not part of this repo's skill-authoring / review-pipeline workflow. |
| `/security-review` | Superseded by `/code-review` specialist routing (ciso-reviewer agent fires automatically). |
| `/update-config` | Bundled generic settings.json editor. Redundant with `/review-permissions` (permissions.allow), `/claude-hook-review` (hooks), `/skill-review` (skill bodies), and `/agent-review` (agent bodies); `model`/`theme` are set via `/model`/`/theme` and persist automatically across renders, and `settings.overlay.json` accepts only a short allowlist of `env` names (see [Auto mode](auto-mode.md#what-to-put-in-settingsoverlayjson)). |
| `/verify` | Manual-verification skill that drives the app to confirm a change. Same scope mismatch as `/run` — claude-config skills and hooks are verified by CI's `tests` check, and `select-tests.py` runs part of that suite locally. |

### Re-enable for your session

Via `/skills` UI: open `/skills`, highlight the skill, press `Space` to cycle to `"on"`, then `Enter`. This writes to that repository's own `.claude/settings.local.json` (gitignored; persists across sessions in that repo).

Persistent per-project: add to the repository's own `.claude/settings.local.json`:

```json
{
  "skillOverrides": {
    "claude-api": "on"
  }
}
```

`.claude/settings.local.json` is per-repository, not per-user — a re-enable added this way applies to sessions in this one repository. It overrides `settings.json` at the same scope, so the repo's `"off"` entry does not win. Remove the entry (or set to `"on"`) to restore. This repo's untracked, home-config-directory `settings.overlay.json` (see [Auto mode](auto-mode.md#what-to-put-in-settingsoverlayjson)) does not cover `skillOverrides`, so a global re-enable still has no untracked home outside per-repo `.claude/settings.local.json`. Reference: [Claude Code skills — Override skill visibility from settings](https://code.claude.com/docs/en/skills.md).

## Skill evals

`evals/run_skill_evals.py` is a local harness that measures each skill's
`trigger-cases.json` against its declared TRIGGER / DO NOT TRIGGER conditions —
either by observing live auto-dispatch (`runtime`) or by asking a model to
classify which skill a query should match (`description-fidelity`). See
`evals/README.md` for usage and the two-method model.

## Skill architecture notes

- **Co-located files come in two roles, neither auto-loaded.** `REFERENCES.md` is an edit-time reference (canonical URLs, key quotes, framework notes that informed the skill's rules) — read by humans and agents when updating the skill, not at runtime. A runtime auxiliary file (e.g., `plan-review/ROUTING.md`, `pr-description/DEFAULT_TEMPLATE.md`, or a gated part, `<skill>/parts/<NAME>.md`) is read by the skill itself via the Read tool at runtime. Both file roles belong to one skill and are not shared across skills.
- **Every `SKILL.md` has a character cap** (`limit_for` in `check-skill-length.sh` holds the number). `docs/design-decisions/skill-character-cap-for-compaction-reinjection.md` states why it exists, and `docs/design-decisions/gated-skill-parts.md` records the gated-parts route. Shortening comes first. Extract only in one of two ways:
  - a gated part, under the parts rule below
  - a path-scoped rule whose need-moment matches a file-read trigger. Cap pressure alone doesn't license this move.
- **At a length cap, shorten by deleting restated text, never by flattening a list.** Delete a paragraph whose rule is already stated canonically elsewhere in the same file. Count a gate as stating the rule only where it fail-closed denies the shape in every spelling the prose covers and its own header lists no known gap for it; otherwise the prose is the only layer and stays.
- **A skill may use parts only when `require-skill-part-read.sh` requires the part and the content cannot be shortened.** The gate covers only `code-review`, so `test_skill_parts_manifest.py` fails a `parts/` directory under any other skill.
- **`plan-review/ROUTING.md` is a runtime auxiliary with read-gate hooks** (content could not be cut; `require-routing-read.sh` and `log-routing-read.sh` compensate for the indirection).
- **`subagent-delegation/SKILL.md`'s gate/review-loop exception section** is the `review-orchestrator` dispatch protocol's one home, so that protocol cannot move to a co-located file.
- **`handoff/SKILL.md`'s template** cannot move to a co-located file without moving its readers: `check-handoff.py` reads its preamble fixture, and the compaction hooks' tests read its section headings and §3.5 list.
- **`pr-description/DEFAULT_TEMPLATE.md` is a runtime auxiliary that needs no read-gate hook** — see `docs/design-decisions/no-shared-skill-partials.md`.
- **Two carve-outs to "URLs live in `REFERENCES.md`."** The split is enforced by `test_skill_bodies_carry_no_citation_urls` in `claude-skills/skills/tests/test_skill_url_placement.py`, which asserts that no `SKILL.md` body or skill part holds an `http(s)://` outside a code region. (1) *A URL inside a fenced code block or an inline code span is not a citation.* It is functional or illustrative — an XML namespace URI a parser needs, an attack payload in a security example, a placeholder in a template — and it stays in the body, because moving it would break the thing it is part of. The test strips code regions before scanning, so this needs no allowlist. (2) *A bare authority name may stay in the body where the claim is contestable* — even after the URL/quote move to `REFERENCES.md`, keep a tag like "Per semver.org 2.0.0" in the body, since `REFERENCES.md` isn't loaded when a user pushes back mid-session. Where the rule is uncontestable, or ships with its own project-level override, use bare prose.
- **Frontmatter has no inclusion fields.** There are no `includes:`, `import:`, or `extends:` frontmatter keys — skills do not support partial inclusion.
- **`@path` import syntax is for `CLAUDE.md` only.** The `@path/to/file` import pattern that works in `CLAUDE.md` files is not supported in `SKILL.md`.
- **Duplicate rule text across skills intentionally.** When two skills need the same rule, copy it into both — do not extract it into a `_shared/` partial or similar abstraction. Duplication is deliberate: it keeps each skill independently readable and avoids brittle cross-skill coupling. If you find yourself wanting a shared partial, that is a signal to reconsider whether the skills should be merged, not a signal to add an include mechanism.
- **Bare-name `Skill()` calls resolve against plugin-namespaced skills.** When a skill's identifier in the available-skills listing is `plugin-name:skill-name`, invoking `Skill(skill="skill-name")` still resolves — the harness accepts the bare name. Prose pointers in calling skills (e.g., "invoke the `skill-name` skill") do not need updating when a skill moves to plugin form.
- **When to gate a review skill with a pre-commit hook.** Gate a review skill only when its target files carry always-loaded context budget or route dispatcher decisions (e.g. `/skill-review` via `require-skill-review.sh`); lazy-loaded targets like `/agent-review` rely on dispatcher-level invocation instead. Bundling an ungated reviewer under a gated plugin's hook would couple two independent consumer contracts — plugin consumers who installed for one enforcement would inherit the other they did not opt into.
- **Fork on working set, not body size.** `context: fork` is a win when a skill's body instructs reading bulk content — raw transcripts, full PR-comment payloads — directly into the invoking conversation, not when the body itself is merely long. Working set is the criterion; check it before adding `context: fork` to any skill.
- **A skill that already runs its reviewers as subagents gains only its body and the findings read-back from forking, and loses capability.** `code-review` and `plan-review` are the skills this rule currently excludes — they run their reviewers as subagents, but the session running the skill still reads each findings file back. Forking would therefore trade `AskUserQuestion` and session-only state for the body plus that read-back.
- **A skill that must ask the user cannot fork.** `AskUserQuestion` is unavailable inside a fork.
- **A skill that branches on session-only state cannot fork.** A fork receives no conversation history, so a step that depends on something only the parent session knows — a plan-mode reminder, for example — silently degrades rather than erroring.
- **A forked skill that writes a gate marker must stay on the default `general-purpose` agent type.** Pinning a review-only agent type to a forked skill would categorically forbid marker writes for any future forked skill that legitimately needs one.
- **A forked skill that ingests externally-writable content must state plainly in its own body that it never invokes `marker.sh` and never invokes a review skill.** A fork runs unsupervised, in the parent's process identity, with the full tool set — this instruction is the author-time control for that exposure.
- **A forked skill returns a path plus a short, skill-defined summary, never its full artifact.** A fork whose return is the full report saves only the body and defeats the point of forking.

## Project-scoped plugins

Four skills that primarily apply to this repo's own workflow — editing `SKILL.md` files, authoring hook scripts, managing plugin versioning, and triaging this repo's own GitHub issue backlog — live as project-scoped plugins in `plugins/` rather than stowed user-scope skills. This keeps them out of the always-loaded skill catalog for downstream projects that stow claude-config but rarely touch these surfaces.

| Plugin | What it provides | When to install |
|---|---|---|
| `skill-management@claude-config` | Commit-time structural validator (catches frontmatter that would silently truncate from the harness's skill listing or fail strict-YAML parsing), plus behavioral-equivalence audit via `/skill-review` | Repos that author their own `SKILL.md` files |
| `claude-hook-review@claude-config` | Review playbook for `.claude/hooks/*.sh` scripts and `settings.json` hook entries | Repos that author their own hook scripts |
| `plugin-semver@claude-config` | Semver and version-field discipline for plugin manifests | Repos that author Claude Code plugins for a marketplace |
| `issue-triage@claude-config` | `/issue-triage`: stateless, report-only triage of open GitHub issues — batched evidence-gathering, cross-batch synthesis, and a claim-verification pass | Repos willing to accept: the operator's own ambient `gh` credential's reach, untrusted issue/comment input, and unredacted artifact retention — no command-level enforcement exists |

Three more plugins also live in `plugins/` but are not part of this repo's own authoring workflow — they provide skills for downstream repos rather than for contributors to claude-config itself:

| Plugin | What it provides | When to install |
|---|---|---|
| `lovable-cloud@claude-config` | Lovable Cloud edge-function, knowledge-sync, and migration-sync skills | Downstream Lovable Cloud project repos |
| `npm-semver@claude-config` | Semver and version-field discipline for the package's own `package.json`, plus a commit-time hook and a reminder to propagate a bump to consumers | Downstream repos that publish an npm package |
| `linear-formatting@claude-config` | Issue-ID auto-linking and comment-formatting conventions for tracker writes | Downstream repos whose tracker MCP server is Linear |

Plugins that ship hooks need the bash and Claude Code versions in `README.md` § "Requirements".

**Plugin dependency:** `skill-management`'s structural validator imports `pyyaml`. At session start, when the venv is missing or out of date, the plugin's `SessionStart` hook provisions a persistent venv at `${CLAUDE_PLUGIN_DATA}/venv` and installs `pyyaml` into it. `./install.sh` does not install anything into the host Python.

Each plugin is installed per-project via `claude plugin install`. For this to work, the claude-config marketplace must be registered on the machine:

```bash
claude plugin marketplace add ~/MyCode/claude-config   # adjust to your actual checkout path
```

Then Claude Code will resolve the plugins from the marketplace. To install any plugin in a downstream project:

```bash
claude plugin install skill-management@claude-config --scope project
claude plugin install claude-hook-review@claude-config --scope project
claude plugin install plugin-semver@claude-config --scope project
claude plugin install issue-triage@claude-config --scope project
```

**Version field convention:** a plugin's `version` is declared in its `.claude-plugin/plugin.json` only — never in a `marketplace.json` entry. Claude Code resolves `plugin.json` first and silently masks any marketplace value, so adding `version` to a marketplace entry only creates drift.

## Tuning the skill-listing budget for your project

Claude Code allocates 1% of the context window for skill descriptions by default (`skillListingBudgetFraction: 0.01`). Run `/doctor` to see current usage; a warning appears when descriptions are dropped.

Stowed skills from claude-config use a small fraction of the skill-listing budget. If a downstream project still sees truncation — because it has many of its own project-specific skills — raise the cap in that project's own `.claude/settings.local.json` at the repository root (create if absent; gitignored automatically, per-project):

```json
{
  "skillListingBudgetFraction": 0.02
}
```

`.claude/settings.local.json` overrides `settings.json` at the same (repository) scope, so this raise applies only to that one project without forking the stowed config. To raise it globally, set `skillListingBudgetFraction` in the untracked `settings.overlay.json` in your home config directory (see [Auto mode](auto-mode.md#what-to-put-in-settingsoverlayjson)); `render-settings.sh` merges it into the `settings.json` Claude Code reads. Reference: [Claude Code settings — skillListingBudgetFraction](https://code.claude.com/docs/en/settings).

Tools have an analogous per-tool lever — `disableArtifact`/`disableWorkflows` — for the two largest eagerly-loaded built-in tool schemas, both disabled by default in the shared `settings.base.json`: see `design-decisions.md` §31.

claude.ai skill sync is also disabled by default in the shared `settings.base.json`: see `docs/design-decisions/claude-ai-skill-sync-disabled-by-default.md` for the recovery path and scope details.

## Project-specific layers

`/plan-it`, `/plan-review`, `/code-review`, `/pr-description`, and `/test-conventions` load a project-specific layer if one exists in the consuming repo — so a project can extend the base skill without forking the public skill body.

- **Location:** `.claude/skills/plan-it-<project>/SKILL.md`, `.claude/skills/code-review-<project>/SKILL.md`, `.claude/skills/plan-review-<project>/SKILL.md`, `.claude/skills/pr-description-<project>/SKILL.md`, or `.claude/skills/test-conventions-<project>/SKILL.md`, placed in the consuming repo. The `<project>` token is freeform; only the prefix (`plan-it-`, `code-review-`, `plan-review-`, `pr-description-`, or `test-conventions-`) is load-bearing.
- **Frontmatter:** any shape works — the parent skill globs for the file and reads it directly via the Read tool. Recommended: `user-invocable: false` to hide from the `/` menu, and `disable-model-invocation: true` to keep the layer's description out of the always-loaded skill-listing budget. Both flags are safe because the parent reads the file, not invokes it.
- **Behavior:** glob runs from the repo root (`git rev-parse --show-toplevel`). Single match → parent reads the file and incorporates its content (checklist merge for `/code-review` and `/plan-review`, check-item merge for `/pr-description`, convention application for `/test-conventions`, rule application for `/plan-it`). Multiple matches → the skill stops — that's a config error in the consuming project, not something the skill resolves. Zero matches → proceeds without a layer.
