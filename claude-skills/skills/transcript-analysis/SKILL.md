---
name: transcript-analysis
description: >
  Analyze Claude Code transcripts for cost, behavior, and review-activity
  statistics; the `cost` subcommand covers token cost, cache efficiency, and
  branch- or repo-scoped dollar cost.
  TRIGGER when: needing any statistic derived from Claude Code transcripts —
  cost, cache efficiency, model mix, subagent-vs-main split, test-failure
  convergence, session or branch history, a denial/friction census, or a
  per-session record of typed prompts and corrections.
  DO NOT TRIGGER when: the ask is a case study or annotated timeline built
  on top of these metrics (use `transcript-narrative`), or the number was
  already produced by this toolkit earlier in the session.
---

The toolkit lives at `~/.claude/scripts/transcript-analysis.py`. Run it directly from the shell.

## Scope confirmation

Before quoting a corpus-wide statistic from this toolkit's output, include the resolved-scope header line verbatim in what you report, and if that line reads "1 root (no ~/.claude/transcript-config-dirs declared)", ask the user whether other Claude accounts exist before treating the number as complete.

Add one of these to the same command to widen a run whose header reads `1 root (active account only; --this-repo or --all-accounts also reads ~/.claude/transcript-config-dirs)`:

- `--all-accounts` reads every declared account with no repository bound.
- `--this-repo` reads all declared accounts, bounded to this repo's worktrees and removed ones under `<main>/.claude/worktrees/`. It replaces `--projects`; pass it for a branch or PR question, as that branch may come from another account.

Widen only for a question that needs accounts beyond the active one, not as a routine rerun. Widened output is not for publication: report it to the owner, never in a public artifact (see `docs/private-project-redaction.md` § "A wider corpus goes to the owner, never into a public artifact"). `--this-repo` together with a single top-level `--config-dir` reads one account. Quoting output publicly needs that bound, but it does not make the run a publication instrument (see `docs/private-project-redaction.md` § "This repository, one account").

**"I found nothing" is one of those statistics.** A zero-match run is the case most likely to be a scoping failure rather than a real result, so quote its header too before reporting the absence — never report an empty result without stating the corpus it was empty across.

`cost --summary` prints no resolved-scope header; it states its scope on its own `Scope:` line instead, in the form `Scope: this repository (matched by directory path), <branches>. This account only, <window>.` So other repos' work can count (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`"). Quote that line rather than asking about branches or accounts.

## Which subcommand to use

| Question | Subcommand or skill |
|----------|-----------|
| Which branches exist? What models were used on each? | `buckets` |
| Did a branch converge or thrash during test debugging? | `fail-seq --branches <branch>` |
| Did the user express frustration more with one model? | `struggle --this-repo --branches <branch>` |
| How much logged time was active vs idle gaps? | `duration --this-repo --branches <branch>` |
| How much work went through subagents vs the main thread? | `subagents --branches <branch>` |
| Map branches to PRs; count per-author review comments | `pr-link --branches <branch>` |
| Which sessions ran review skills, hit a hook denial, or spawned reviewer agents? | `review-trace` |
| Which denial/friction shapes recur across sessions — a corpus-wide census, not per-session? | `review-trace --deny-summary` |
| Which skills did a branch invoke, by source (auto-trigger / routing / `/slash`)? | `skill-invocation --branches <branch>` |
| Where did a human push back on an AI review's output? | `judgment-pair` |
| What prompts did I write, and where did I redirect Claude? | `user-input` |
| Which replies corrected an agent, or which questions could I not answer? (yields a raw file, not an answer) | `correction-candidates`, only per the Caveats bullet's runbook |
| What did I do in reply to agents, and which replies point at a problem in an agent's message? | `/correction-labels`, over the files `correction-candidates` wrote |
| Is Opus spend doing Sonnet-tier code-read/write in parent sessions? | `audit-routing --since 35d --redact` |
| Which lever costs the most in actual dollars — cache read/write, output, or input? | `cost --since 30d` |
| How much does idle-gap prompt-cache TTL-expiry rebuild cost, and is it concurrent-session switching or real breaks? | `cache-rebuild --since 30d` |
| Which prompt-cache TTL should the main or everything-else bucket run, and does every root agree? | `cache-rebuild --ttl-verdict --since 30d` |
| What did this branch cost, as a publish-ready aggregate for a PR body? | `cost --this-repo --branches <branch> --summary` |
| Are reviewer dispatches producing real findings, and do sessions then edit what was cited? | `reviewer-yield --since 30d --redact` |
| Is spend climbing week over week? | `cost-trend` |
| What's this repo's durable week-over-week cost/efficiency history, beyond what live transcripts still retain? | `cost-ledger` |
| What did each merged PR cost, joined against its size, rework, and review surface? | `pr-cost` |
| What did this account spend per PR and per review in a date range, as a Slack post for its project owner? | `/period-cost-report` |
| What did each code-review / plan-review / ready-for-review round cost on each branch, subagents included? | `review-round-cost` |
| Why did one branch's review loop cost what it did and run so many rounds, and which branches are worth auditing? | `/review-loop-cost-audit` |
| How many review rounds and subagent spawns did a branch take, as counts for a public PR body? | `cost-counts --this-repo --branches <branch>` |
| What's the approximate startup-burn cost of continuation sessions per branch (a handoff-overhead proxy)? | `workstream-cost` |
| Do `code-writer` diffs draw must-fix findings on downstream code-review? | `author-outcome` |
| Which client or profile does spend belong to? | `cost --by-project --config-dir <dir>` |
| What fraction of Opus code-read turns are clearly dispatchable vs. read-then-edit loops? | `audit-routing-shape --since 35d` |
| Pull a random sample of Opus code-read turns for delegation judgment curation | `audit-routing-samples --since 35d --sample 50 --seed 1` |
| What did a specific subagent type actually cost over a date range, and what would it have cost at another model? | `subagent-mix --since-date <date> --until-date <date> --reprice-as <model-id>` |

## Reading fail-seq output

```
Total runs: 12  Failing: 3 (25.0%)  Longest consecutive-failing streak: 2
Sequence: 0 0 5 0 0 0 3 0 0 0 0 0
```

- **Convergent** (expected): a spike followed by zeros — the signature of a root-cause fix. The sequence above is convergent.
- **Thrashing** (flag for review): oscillation like `8 6 9 7 8` with no sustained run of zeros — a model not closing on a fix.
- The `longest consecutive-failing streak` is the load-bearing metric. A streak of 1–2 is normal (fix lands next run). A streak of 5+ warrants a closer look at the sequence and what was happening between those runs.

## Reading user-input output

```
Total sessions: 12   Fresh prompts: 47   Explicit corrections: 6 (12.8%)
```

Three classifications appear in the output:

- **INITIAL** — the first typed prompt in a session. Sets the direction of the conversation.
- **FOLLOWUP** — a subsequent prompt with no frustration-phrase match. Quiet redirects: refining scope, asking follow-up questions, or continuing the thread without explicit frustration.
- **EXPLICIT_CORRECTION** — a subsequent prompt containing a phrase from the `struggle` phrase list (e.g., "try again", "not that"). The matched phrase is noted in parentheses.

Every non-INITIAL prompt counts as a course correction under the "frustration phrases + all follow-up prompts" definition. The FOLLOWUP vs EXPLICIT_CORRECTION split lets you distinguish polite redirects from explicitly frustrated ones.

Use `--corrections-only` to strip initial prompts when you only want the steering moments. Use `--since`/`--until` to focus on a date window (e.g., a sprint or a specific project phase).

## Caveats

- The default scope of `fail-seq`, `subagents`, `pr-link` and the other commands that read every declared account union all config dirs in `~/.claude/transcript-config-dirs`. `docs/transcript-analysis.md`'s "Corpus scope: the declared-roots file" section lists the narrowed commands, which read the active account unless `--this-repo` or `--all-accounts` widens them.
- Redaction differs by subcommand. Treat a subcommand's output as unredacted unless `docs/transcript-analysis.md` documents its redaction.
- `--branches` filters records by `gitBranch` string only, never by project dir or root — under a multi-root scope it pools same-named branches across every declared account into one tally, with no per-account signal.
- Treat the sequence view as the primary read; the aggregate rate is corroborating. The `N failed` count is a coarse proxy: it matches any `N failed` in tool output, including pre-existing failures and intentional baseline runs. A failing run redirected to a file reads as 0. Each Bash search of a log whose path names the test runner as a word counts as a run.
- Subagent (`isSidechain`) turns are excluded from `fail-seq` and `struggle` — reviewer, `Explore`, and `code-writer` agents are not the debugging surface these subcommands measure.
- Durations from `duration` are wall-clock dominated by idle gaps. Look at `Active(min)`, not `Span(min)`.
- `pr-link` requires `gh` and network access. `cost-ledger --record` writes to `$CLAUDE_CONFIG_DIR/cost-ledger.md` by default (override with `COST_LEDGER_PATH`) and requires `~/.claude/scripts/config-get.sh cost_ledger_recording` to exit 0 (see `docs/config-file.md`); `docs/transcript-analysis.md`'s opening lists name every subcommand that calls `gh` and every one that writes to disk.
- A model-vs-model comparison is only meaningful when there are multiple all-Opus and all-Sonnet execution branches. One or two branches per model is directional, not a controlled A/B.
- `review-trace` locates candidate sessions; it does not judge whether a review caught a *material* issue — that read is qualitative. Use `--since`/`--until` (inclusive day bounds) for before/after-a-date analysis, `--deny-only` to isolate sessions that hit an enforcement hook, and `--deny-summary` for a corpus-wide census by hook, by command shape, and their cross-tab, plus a friction-kind breakout — a distinct axis from denials — see `docs/transcript-analysis.md`'s `review-trace` section for the full output shape.
- `judgment-pair` captures what the human said immediately after a review output. Tool-result turns, `isMeta` injections, `isCompactSummary` records, and task notifications between the review and the user reply are automatically skipped. Use `--out` to save output to a file for offline curation.
- `--corrections-only` and `struggle` false-flag forwarded `<task-notification>` subagent-summary text as human corrections (see GH-752) — verify a flagged turn is inside an actual human message before treating it as one.
- `correction-candidates` writes raw text to a file and classifies nothing. Run it only by following every step of `docs/transcript-analysis.md` § "Running on each machine" in order. A general go-ahead waives none.
  - Never put the file's contents, or those of a hidden `.correction-candidates-*` temp file, in a session by Read, Grep, Bash or script beyond the runbook's own checks and `/correction-labels`'s steps. An unarmed guard is no permission; a denial is final.
  - Keep everything the runbook's step 6 reports in the session, the header included: never put any of it in a commit, PR, issue, comment or handoff file.
- `user-input` prints raw prompt text verbatim regardless of `--redact`, because no `--redact` implementation in this file scrubs message content. Review output before pasting it anywhere public.
- `audit-routing --redact` remaps project names and session IDs to anonymized labels. That makes labels safe, not figures or the scope header (root count, raw `--projects` value); `docs/private-project-redaction.md` § "Publishing a tooling measurement" governs which figures reach a public issue.
- `reviewer-yield --redact` prints each agent type not defined in this toolkit's own `agents/` directory as `agent-type-<N>` in both tables, at any root count. Without it, every type prints by its own name with ASCII control characters removed. The labels are stable within one run only. A failed `git` lookup relabels every type. Nothing else in the output changes. The relabel makes agent-type names safe, not figures or the scope header; `docs/private-project-redaction.md` § "Publishing a tooling measurement" governs what reaches a public artifact.
- `cost` redacts project names and session IDs by default (the opposite of `audit-routing`'s opt-in `--redact`) — pass `--no-redact` only for local use, never for output headed to a public issue.
- Every subcommand that registers `--no-redact` (`cost`, `cache-efficiency`, `cache-rebuild`, `context-composition`, `context-distribution`, `edit-format`, `handoff-signal-response`, `plan-boundary`, `read-scope`, `rearm-backtest`) refuses it above one root with `<subcommand>: --no-redact is refused when more than one root is in scope; drop --no-redact` on stderr and exit 2. Drop the flag. The redacted rerun makes labels safe, not figures; `docs/private-project-redaction.md` § "Publishing a tooling measurement" governs what reaches a public artifact.
- `cost`'s default redaction makes labels safe, not figures. Under a multi-root scope its totals, rates, and medians are pooled absolutes across accounts, which `docs/private-project-redaction.md` § "Publishing a tooling measurement" keeps out of every public artifact — report them to the owner instead. `--summary` is the one mode scoped for publication; `--share-only` keeps raw absolutes out of the agent's context on a wider read that stays private.
- `cost --config-dir` unions extra account profiles into one report on top of the declared-roots default; `--this-repo` and `--no-redact` are refused in that mode. Redacted labels (`private-project-N`, `account-N`) are comparable between two reports only when the same declared-roots file produced both — a changed root set renumbers every ordinal (each run still prints a corpus fingerprint).
- `--projects` defaults to `*`, every project, except that a bare `pr-cost` reads the repo scope (`docs/pr-cost.md` § "Capture scope, rounds absence and earliest activity"). Scope it with `--this-repo` or an explicit glob (see `docs/transcript-analysis.md`'s "Scoping to this repo" section for the derivation and its gaps). The default reads the active account only on the subcommands `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file" lists and every declared root on the rest. `buckets`' Date range column describes whatever the glob matched rather than a bounded window — `buckets` takes no `--since`/`--until`; use `review-trace --since/--until` for a bounded window.
- `review-trace` output is not publish-safe at its default scope — each event line's branch string can carry a ticket ID or project name. `review-trace`'s timeline, `buckets`, `struggle`, and `duration` read the active account unless `--this-repo` or `--all-accounts` widens them. `fail-seq`, `pr-link`, `review-trace --deny-summary`, and `handoff-signal-response` without `--sample` pool every declared account. An explicit single top-level `--config-dir` is the one control that bounds a run to one named account — `--this-repo` does not imply single-account scope, since it unions across every declared root. Bound the run with `--this-repo` and a single top-level `--config-dir` (see "Scope confirmation" above) before quoting any of these anywhere public. The bound does not make a run a publication instrument. No `skill-invocation` run is a publication instrument, with or without `--projects` or `--config-dir`.

## Writing up a finding for a durable or public document

- **Resolving real identity to read a session's own trace content is a legitimate internal step, but never let it leave your own reasoning — the write-up states the generalized fact only.** (`--branches`/`--this-repo` filtering matches the real underlying value, so correlating a redacted, opaque `account-N/branch-M` figure back to its actual transcript may require temporarily resolving the real branch or repo — for example, to judge a long round-tail's genuine-work-vs-thrash.) Never state any of:
  - the branch
  - the repo
  - the PR number
  - the account name
- **A generalized statistical fact about a single outlier is safe to publish only when stripped of anything that could correlate it back to its source.** "One branch reached 50 review rounds" is fine on its own — nothing to redact. (Use a made-up round number for this kind of illustration, not a real observed figure — a real one drifts out of date the next time someone re-measures.) Any of the following turns the same fact into a structural fingerprint (see the repo CLAUDE.md's "Also redact structural fingerprints and provenance" section) even with the name stripped out:
  - a date
  - a dollar figure specific to that one item
  - detail specific enough to narrow which branch or project it could be (e.g. naming the exact hook, gate, or denial message that fired)
- **Don't enumerate account or project *types* in a write-up, even generically.** A phrase like "across every account (type-A, type-B, type-C)" discloses the operator's own business structure — how many kinds of relationships exist — independent of any name. Prefer an aggregate phrasing ("across the corpus," "pooled across N accounts") that states the scope was multi-account without characterizing what the accounts are.

## Example usage

```bash
# Survey all branches in the active account (add --all-accounts for every declared account)
python3 ~/.claude/scripts/transcript-analysis.py buckets

# Compare two branches side by side
python3 ~/.claude/scripts/transcript-analysis.py fail-seq --branches feat-TICKET-101,feat-TICKET-202

# Link branches to PRs and count one author's review comments
python3 ~/.claude/scripts/transcript-analysis.py pr-link \
  --branches feat-TICKET-101,feat-TICKET-202 --author alice

# Find sessions that hit an enforcement-hook denial
python3 ~/.claude/scripts/transcript-analysis.py review-trace --deny-only

# Review activity in a date window (e.g. before vs after a skill landed)
python3 ~/.claude/scripts/transcript-analysis.py review-trace --since 2026-01-01 --until 2026-03-31
```

For narrative case studies and annotated timelines built on top of these metrics, use `transcript-narrative`.
