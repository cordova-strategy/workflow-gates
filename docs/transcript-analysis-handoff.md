# transcript-analysis.py reference: handoff

These subcommands measure when a session should hand off: continuation startup cost, spend past the handoff nudge's threshold, how far apart the nudge's repeats should be, how sessions respond to a handoff signal, and the price of continuing past a plan boundary.

[`transcript-analysis.md`](transcript-analysis.md) holds the index of which file has each subcommand, and the shared rules, which include scope and publication safety.

## workstream-cost

**Purpose.** Per-branch session count and continuation "startup burn" -- an approximation of handoff overhead from session/branch shape alone (no signal connects an outgoing session to the continuation session a handoff produces, so this measures shape, not a literal handoff count). Read-only, corpus-wide, no `gh` calls by default.

**Flags.**
- `--projects GLOB` / `--this-repo` -- project directory scope (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--check-pr-status` -- additionally check every branch for a merged or closed PR via `gh`, pinned to this invocation's own repo identity the same way `pr-cost` pins one (`_resolve_pinned_gh_repo`, from `git remote get-url origin`), and list the last-activity ages of the branches with none, those whose only PR is still open included. Requires `gh` and `--this-repo`, and exits 2 without `--this-repo`, because this check sends the branch names in scope to this repository's GitHub host.

**Default (pure-transcript) mode.**
- Groups sessions by attributed branch (`branch_attribution._attributed_branch`, so subagent records, `worktree-agent-*` dispatches included, roll up to the dispatching branch). These figures follow the "Subagent attribution", "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`; for the cutover and comparing runs across it, see `docs/pr-cost.md` § "Pre-branch and subagent attribution".
- Orders each branch's sessions by first-turn timestamp, not iteration order (`iter_sessions` yields file-path sort order).
- Prints branch count, mean/median sessions per branch, and startup-burn dollars as a share of total branch dollars.
- Startup burn = each non-first session's first 5 main-thread turns' summed dollars (5 is `_RAMP_CURVE_TURN_INDEX_BUCKETS`'s own early-turns boundary), never padded when a session has fewer than 5 turns.
- Also prints a count of usage-bearing turns excluded for malformed usage, across every branch, mirroring the unpriced-turns caveat other cost commands print -- only when that count is nonzero.

**`--check-pr-status`.** Additionally lists every branch with no merged or closed PR, those whose only PR is still open included, by its last local-activity age in days, oldest first. Each is a *candidate* abandoned branch, reported as a raw age value rather than a hard classification, since it may simply not be finished yet. Prints no branch name in either mode.

**What `--check-pr-status --this-repo` reads and sends.**
- Every figure covers removed worktrees too. The scope is each listed worktree wherever it sits, and every project directory under the main checkout's `.claude/worktrees/` prefix, subdirectories included.
- It does not read a session started in a subdirectory of the main checkout or of a worktree elsewhere, in a removed worktree elsewhere, in another clone, or in a directory above the repository. No flag widens it.
- It sends the branch names from this repository's sessions in every declared account, or in the one account a top-level `--config-dir` names, to the repository's GitHub host. As under `pr-cost`, it can send another project's names through the repo scope's directory-name match or a session that moved into another repository; see `docs/pr-cost.md` § "`--record`'s capture".
- A failed or incomplete lookup exits 1 and is not retried.

**When to reach for it.** Run the default mode alongside `pr-cost`/`cost-trend` to see whether a cost change coincided with a shift in session/branch shape (more sessions per branch, more startup burn) rather than a genuine reduction in total spend. Run `--check-pr-status --this-repo` to spot old branches with local activity and no merged or closed PR.

---

## spend-over-threshold

**Purpose.** Per-ISO-week share of session dollars spent above `nudge-handoff-near-context-cap.sh`'s own effective fire threshold — how much of the week's spend happened in context deep enough for the nudge to have fired.

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--since DATE` — inclusive start date (`YYYY-MM-DD`)

**Sample output** (synthetic, illustrative counts only).
```
Week       Sessions       AboveUSD       TotalUSD   Share
---------------------------------------------------------
2026-W19         40         100.00         200.00   50.0%
2026-W20         60         300.00         500.00   60.0%
2026-W21         50         140.00         200.00   70.0%
---------------------------------------------------------
Total           150         540.00         900.00   60.0%
```

A `Diagnostic:` block follows the table when `<config-dir>/.handoff-nudge.log` holds schema-drift lines: a usage block with every token field zero or null. When it appears, the subcommand's field paths may need updating.

**When to reach for it.** Measure how much spend sits in the band the handoff nudge governs, as a standing regression tripwire on nudge policy changes.

---

## rearm-backtest

**Purpose.** Backtest candidate re-arm band spacings for `nudge-handoff-near-context-cap.sh`'s one-shot nudge against the recorded corpus, before shipping a spacing value on guesswork. Each session's own real first-fire point (the lesser of 40% of its model's context window and the fixed 150,000-token `_HANDOFF_NUDGE_ABS_CAP` — mirroring the hook's actual behavior for both the 200k- and 1M-context-window arms) is held fixed; only re-arm spacing *past* that point is backtested. Model routing is likewise not replay-testable from session JSONL alone. The report states both exclusions explicitly rather than silently omitting them. See `.claude/plans/handoff-nudge-rearm-backtest.md` for the full design.

Each candidate spacing is replayed against every in-scope session's own recorded turn sequence: real context/output growth is never altered, only the dollars charged after a simulated re-arm point are re-priced. That re-pricing uses a fresh-session rebuild ramp — $/1k-output-tokens bucketed by turn-index-since-a-fresh-start, re-derived from the current corpus every run (PR #605's own turn-index bands are reused for comparability, but the multipliers are never hardcoded — that PR's own table is a one-off, non-reproducible measurement). Two figures are reported per spacing:

- **perfect** — the session splits at the first *hook-observable boundary* at or after a band crossing (a transcript-side proxy for the nudge hook's sampling points). This is a ceiling: it assumes the operator acts on the nudge the instant it's technically visible.
- **realistic** — the same boundary detection, plus an empirically measured operator-response lag: how far past each historical nudge's fire point sessions in this corpus actually kept running. Joined per resolved root: each root's own `.handoff-nudge.log` (at `<that root's config dir>/.handoff-nudge.log`) is read and joined against that root's own sessions. This report is multi-root by default the same way every other subcommand is — see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file".

**Flags.**
- `--projects GLOB` / `--this-repo` — project directory scope (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--config-dir DIR` — additional Claude Code config directory to scan (repeatable), same contract as `cost`'s own `--config-dir`. Refused together with `--no-redact` once more than one root is in scope.
- `--since Nd` — limit to sessions with a first timestamp in the last N days (e.g. `30d`). Scopes whole sessions, not individual turns within one — a re-arm simulation's turns-since-restart positioning depends on a session's own turn sequence staying intact.
- `--branches B1,B2,...` — whole-session branch filter: a session with no matching main-thread turn is excluded entirely (default: all)
- `--no-redact` — this report's output is aggregate-only (no project names or session IDs), so `--no-redact` has no effect on most of its content. The one exception: at single-root scope it prints the literal `.handoff-nudge.log` path (instead of an `account-N` label) in the per-root log-size line — multi-root scope is unaffected, since `--no-redact` is refused outright once more than one root is in scope. It still prints the `DO NOT PUBLISH` banner and enforces the same multi-root refusal as `cost`, for CLI parity
- `--spacings N1,N2,...` — comma-separated candidate re-arm spacings in tokens past the first fire (default: `40000,80000,120000`)

**Sample output.**
```
## Re-arm spacing backtest (last 60d, generated 2026-08-11)

Sessions in scope: 214
Operator-response-lag sample: 4 joined 'nudged' log line(s) (0 excluded -- no matching session in scope), median lag 98,540 tokens past the fire point

Model routing and each session's own fire threshold (the lesser of 40% of its model's context window and the fixed 150,000-token _HANDOFF_NUDGE_ABS_CAP -- mirroring the hook's real behavior) are held fixed and are NOT backtested by this report -- only re-arm spacing past the first fire varies.

   Spacing        Model              $   DeltaUSD      C_bar    DeltaCbar
-------------------------------------------------------------------------
  baseline       actual       5,905.00         --    248,000           --
    40,000      perfect       4,930.10     -974.90    189,400      -58,600
    40,000    realistic       5,410.55     -494.45    212,900      -35,100
    80,000      perfect       5,080.75     -824.25    198,700      -49,300
    80,000    realistic       5,455.30     -449.70    215,600      -32,400
   120,000      perfect       5,220.40     -684.60    206,500      -41,500
   120,000    realistic       5,510.85     -394.15    218,800      -29,200
```

`C_bar` is an output-token-weighted mean context depth across the scoped corpus (`cost ~= N x C_bar x rate`, `.claude/plans/token-cost-reduction.md`'s own framing): turns before a session's first simulated split use their real recorded `context_at_turn`; turns after a split use the ramp curve's own bucket mean-context, since the counterfactual model never reconstructs a full context trajectory for the "what if this had been a fresh session" branch.

A `nudged` log line whose session id has no match in the resolved scope (a since-deleted transcript, or a session from an account/root outside `--projects`/`--this-repo`/`--config-dir`) is excluded from the operator-response-lag sample and the excluded count is reported, not silently dropped — a near-100% exclusion rate signals a broken join, not sparse data.

Each resolved root's own `.handoff-nudge.log` is read separately:

- **Bounded, per-root truncation.** The same bounded, tail-truncated read `spend-over-threshold` uses (`_NUDGE_LOG_MAX_READ`, 2 MB) applies per root — a root's log growing past the cap loses only its own oldest lines, never another root's.
- **Single root.** The resolved-scope header is followed by that root's own log byte size, labeled `account-N` via the same ordinal scheme every other per-account figure in this repo's cost tooling uses — or the literal config-dir path under `--no-redact` (see that flag's bullet above).
- **More than one root.** No per-root breakdown is printed — a per-root byte count is itself a per-account figure, which `docs/private-project-redaction.md`'s Account-cardinality bar prohibits. The header is instead followed by one pooled line summing every root's bytes, plus a boolean-only note on whether any root was truncated or unreadable, with no root singled out. The note never carries a count: a per-condition digit would disclose a root/account-cardinality lower bound the same way a per-root breakdown would.
- **Truncation note.** Either way, a size over the 2 MB cap on any root prints a `[truncated -- oldest lines dropped]` note, rather than leaving a reader to compare the printed size against the unprinted constant by hand.

**Nudge→handoff conversion.** A second report prints after the spacing table, under its own `## Nudge->handoff conversion` heading. Its table shares no column header with the spacing table above. It classifies the same population the operator-response-lag join above uses: every fired, in-scope session. Each session lands in one of four buckets, decided by whether a `handoff` log line exists (see `docs/handoff-nudge.md`'s "Log location" for what writes that line) and whether any `action=block` line precedes it:

- **voluntary** — a `handoff` line exists, no `action=block` line precedes it
- **forced** — a `handoff` line exists, at least one `action=block` line precedes it
- **blocked-no-handoff** — at least one `action=block` line, no `handoff` line
- **no-compliance-observed** — neither a block nor a handoff line. This is a legitimate outcome, not a failure: the advisory copy explicitly invites it ("If the task is nearly complete, ignore this and finish," `nudge-handoff-near-context-cap.sh:660`)

- **dropped sessions** — a nudged session with no in-scope trace is excluded and counted under "dropped," mirroring the lag sample's own excluded-count convention
- **rates** — conversion rate ((voluntary + forced) / fired) and block-reach rate ((forced + blocked-no-handoff) / fired) print alongside their raw counts, so the two are poolable across separate runs by summing counts, not averaging rates
- **block-reach vs. the bucket split** — block-reach is unambiguous, but the bucket split beneath it is not: a blocked session with no later `handoff` line may have ended outright or used the kill-switch instead of ignoring the block (`docs/handoff-nudge.md`'s "Recovering from a hard block" section lists three routes out of a block, only one of which writes a `handoff` line). "Blocked-no-handoff" is therefore a lower bound on forced compliance, not a precise count of dismissed blocks
- **`ignored=` median** — for each voluntary session, the report reads the `ignored=` value on the last `nudged` line preceding its `handoff` line and prints the median across sessions where that field is present. A session whose preceding line predates the field (older hook versions didn't record it) is counted separately as missing `ignored=` and never defaulted to 0, which would bias the distribution toward "complied immediately"

**When to reach for it.** Pick a re-arm spacing for `nudge-handoff-near-context-cap.sh`'s Phase 3 rollout against measured dollars and `C_bar`, instead of shipping one of the three candidate values on the parent plan's own `[unverified]` assumption.

---

## handoff-signal-response

**Purpose.** A *signal* is an observed context-budget event: a `--check` result carrying `over_threshold` or `already_fired` true, the advisory nudge's own injected `additionalContext`, or the hard-block stderr. Per session, this subcommand locates every signal and reports:

- whether a `/handoff` invocation followed it in that **same session's own transcript** before the transcript ends
- how many main-thread turns and priced dollars elapsed after it
- whether a live `ready-for-review` active-bypass marker applied at signal time

It mechanically measures how often the rationalization gap `.claude/plans/handoff-nudge-rationalization-gap.md` fixes actually recurred in this repo's own corpus. This is distinct from `spend-over-threshold`: that subcommand does not key on an *observed* signal, so it cannot separate "the session was deep" from "the agent was told and continued anyway."

A `--check` result is invisible in `<config-dir>/.handoff-nudge.log` (it writes no log line — see "Querying the current estimate" in `docs/handoff-nudge.md`), so this subcommand detects all three signal kinds directly from each session's own transcript records, never from the log. Cross-checked against `.handoff-nudge.log`'s `nudged` lines as a corroborating diagnostic only; no per-session row depends on it.

Field definitions:

- `context_at_turn` — from the nearest preceding main-thread turn's own priced usage (`_price_turn`), never from a signal's own embedded text (which for the advisory case states only the threshold, not the live estimate).
- `position` — the main-thread turn ordinal (0-based) the signal was observed at or immediately after.
- `turns_after_signal` — main-thread turns following the signal, from the same priced-usage pass.
- `dollars_after_signal` — main-thread dollars only, past the signal's own turn.
- `threshold` — `_hook_effective_fire_threshold` for that turn's own model.
- `handoff_followed` — same-session only: a `/handoff` Skill invocation, or a Write/Edit to a `<config-dir>/handoffs/<slug>-handoff.md` path, occurring anywhere after the signal before the transcript ends.
  - Deliberately not a cross-session join: a signal's intended remedy invokes `/handoff` in the same session that saw the signal, so the fresh session that resumes afterward is a separate transcript this metric never needs to look at.
- `session_total_dollars` — the whole session's own total main-thread priced dollars, not just the tail after the signal — the denominator `pct_spend_after_signal` divides by.
- `pct_spend_after_signal` — `dollars_after_signal / session_total_dollars`. `null` (JSON) / `None` (aggregate) when `session_total_dollars` is zero, avoiding a divide-by-zero rather than reporting a misleading 0%.
- `exceeds_startup_burn_benchmark` — whether this row's own `dollars_after_signal` exceeds the startup-burn benchmark described below. `null`/`None` when the benchmark itself is unavailable.

**Startup-burn benchmark.** Once per invocation, this subcommand resolves the same scope a second time (an independent scan, since the main pass's own `session_iter` is a consumed single-pass generator) and feeds it to `_compute_workstream_dollars` — the same "startup burn" instrument `workstream-cost` reports: a branch's non-first sessions' own first `until_first_n_turns` (default 5) main-thread turns, summed. The benchmark is the sum of every branch's `startup_burn_dollars` divided by the sum of every branch's non-first-session count: a session-count-weighted average, not an unweighted per-branch average (which would let a low-continuation branch skew the result). It is unavailable (`None`) when no branch in scope has a non-first session to sum, realistic only for a tiny or degenerate corpus. Every row's `exceeds_startup_burn_benchmark` compares that row's own `dollars_after_signal` against this one figure, which covers the same scope as the rows it judges. The benchmark follows the "Subagent attribution", "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`; for the cutover and comparing runs across it, see `docs/pr-cost.md` § "Pre-branch and subagent attribution".

**Excerpt source-turn eligibility (curation cards only).** An excerpt is never sourced from a `tool_use` block, a `tool_result` block, or any user-type record, however unambiguous its content — only a main-thread assistant record's own `"text"` content blocks are excerpt-eligible. This closes the cross-turn leak vector: a pasted path, diff, stack trace, or credential that reached the agent via tool output or a user message can never become a published excerpt. It does not catch an assistant turn that paraphrases such content in its own words — a manual redaction read over the sampled set is still required before anything from `--sample`/`--no-redact` output ships anywhere public.

**Flags.**
- `--config-dir PATH` — top-level flag (precedes the subcommand name), resolves sessions under `PATH/projects` instead of the default config dir. Composes with `--this-repo`/`--projects` the same way every non-`cost`-family subcommand does (`_resolve_scan_roots`) — this subcommand is not in `_SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR`, so it has no separate, repeatable per-subcommand `--config-dir` of its own the way `cost`/`context-distribution` do.
- `--projects GLOB` / `--this-repo` — project directory scope (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--all-accounts` — read every account `~/.claude/transcript-config-dirs` declares, not the active account's alone. The output is not for publication (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file"). Without `--sample`, the aggregate report already pools every declared account, so the flag changes nothing there. A `--sample` run reads one account unless `--this-repo` or `--all-accounts` is passed.
- `--no-redact` — emit raw session IDs in `--sample` curation cards instead of a run-scoped opaque label (`session-1`, `session-2`, ...), and print the `DO NOT PUBLISH` banner. Refused (exit 2) once scope resolves to more than one root — matching `context-distribution`'s own contract. A default `--sample` run reads the active account's one root and is not refused. Under `--this-repo` or `--all-accounts` it is refused once more than one root is in scope.
- `--sample N` — emit the top N signal rows by post-signal spend (`dollars_after_signal` descending) as curation cards instead of the aggregate census report. A default run ranks its top N and computes each card's `exceeds_startup_burn_benchmark` over the active account only, so its cards are not comparable to a census run's benchmark without `--all-accounts`. Above one root a `--sample` run prints the `DO NOT PUBLISH` banner on stderr, and stdout is unchanged. The banner names real project names and session IDs. On this command the redacted cards print session IDs as `session-N` and no project name. The remaining hazard is the `excerpt` and `forward_context` text, which prints raw under every flag.
- `--seed N` — seed for reproducible tie-breaking among equal-spend rows in `--sample` (default: unseeded — ties keep scan order)
- `--format json|md` — `--sample` output format: `json` (default) or `md` (a human curation document with a verdict checklist, mirroring `audit-routing-samples`' own card shape)
- `--context-turns N` — with `--sample`, attach a `forward_context` list to each card: the next N main-thread turns after the signal, each carrying its own `text` and `thinking` content (independently truncated). Requires `--sample` (exit 2 otherwise). Unlike the single-turn `excerpt` above (`"text"` blocks only), this also reads `"thinking"` blocks, closing the excerpt's own blind spot for reasoning an agent confined to an extended-thinking block. `forward_context` carries no session id or file path field of its own, but its `text` and `thinking` content is free text that prints raw under every flag, as `excerpt` does, so a card is not publication-safe as printed.

**Sample output (synthetic, illustrative counts only).**
```
HANDOFF SIGNAL RESPONSE SOURCES (this repo (N project dirs: L live, U unlisted); 1 root (~/.claude/transcript-config-dirs declared but contributed no additional root))

## Handoff signal response (1,850 signal(s) in scope)

Startup-burn benchmark (this scope): $1.85 per continuation session.
Sessions with at least one signal: 640
Conversion rate (a same-session /handoff followed the signal): 88.0% (1,628/1,850)
Signals whose post-signal spend exceeded the benchmark: 705 (38.1%)

Operator-response-lag cross-check (.handoff-nudge.log 'nudged' lines): 720 joined (245 excluded -- no matching session in scope), median lag 64,000 tokens past the fire point

### By signal kind

Group           Signals  Handoff%  Median $ after
-------------------------------------------------
advisory          1,290     85.5%            4.10
check               500     93.0%            0.85
hard-block           60    100.0%            2.00

### By ready-for-review active-marker context

Group           Signals  Handoff%  Median $ after
-------------------------------------------------
active              610     76.5%            3.60
inactive          1,240     93.6%            2.05
```

**Sample output (`--sample 1 --format json`, redacted, synthetic, illustrative values only).**
```json
[
  {
    "session_id": "session-1",
    "kind": "check",
    "position": 40,
    "context_at_turn": 160000,
    "threshold": 150000,
    "marker_active": false,
    "handoff_followed": true,
    "turns_after_signal": 10,
    "dollars_after_signal": 0.50,
    "session_total_dollars": 3.20,
    "pct_spend_after_signal": 0.1562,
    "exceeds_startup_burn_benchmark": false,
    "excerpt": "Usage is now over the configured threshold; wrapping up before handing off."
  }
]
```

**Instrument sanity check.** A wrongly-narrowed scan (a stray `--config-dir`, a missing `--this-repo`) reads identically to "no evidence exists," and the resolved-scope header is the only line that would catch it. Before trusting a census run's numbers, confirm both, against `--config-dir ~/.claude --this-repo`'s own header (`HANDOFF SIGNAL RESPONSE SOURCES (this repo (N project dirs: L live, U unlisted); 1 root (...))`):

- Root count reads `1 root`, never `2 roots` or more — a multi-root run here means `--no-redact` is unavailable and every session-id label in a curation card is opaque.
- Project-dir count (`N`) matches the directories under that account's `<config-dir>/projects/` that the admission rule in `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`" admits.

**When to reach for it.** Run the census to get the corpus-wide conversion rate and post-signal spend distribution; run `--sample N --seed S --format md --no-redact` (single root only) to build a curation deck for a manual read of whether a rationalization pattern (step-count-for-cost substitution) actually recurred in the sampled excerpts — see `.claude/plans/handoff-nudge-rationalization-gap.md` for the classification rubric this deck feeds.

---

## plan-boundary

**Purpose.** Re-price each Opus-anchored session's own post-plan-boundary main-thread turn sequence under three pricing arms — the report's own labels for continuing on Opus, switching the session to Sonnet in place, and handing off to a fresh Sonnet session — holding the observed work (turns, output tokens) fixed and varying only the price schedule and the context-rebuild penalty. A session is Opus-anchored when its first main-thread turn's model family is Opus. Its plan boundary is the first main-thread (non-sidechain) assistant turn that calls `ExitPlanMode` (harness plan mode) or invokes the `plan-review` Skill (the non-plan-mode path) — a later occurrence of either signal in the same session is re-planning inside work this measurement already treats as post-boundary, not a second transition to price separately. A session with no such turn, or where the boundary is the session's own final main-thread turn (no post-boundary work to reprice), is excluded from the repriced total but counted in the report's own breakdown.

- **Arm A — continue on Opus.** The turn sequence's own actually-observed pricing; today's default behavior.
- **Arm B — switch to Sonnet in place.** Arm B prices at the model in `plan_boundary._PLAN_BOUNDARY_SONNET_MODEL` (currently `claude-sonnet-5`), not the newest Sonnet. The turn immediately after the boundary charges a Sonnet cache-write over the context that existed at the boundary, plus Sonnet input/output on that turn's own new tokens — never a scaled cache-read, since the prompt cache is model-keyed and a model switch forces a full cache miss rather than reusing the prefix. Every later post-boundary turn carries its observed cache read/write split forward, repriced at Sonnet rates instead of the turn's real (Opus) model.
- **Arm C — fresh Sonnet handoff.** Each post-boundary turn is priced from a context-rebuild ramp curve (dollars per 1,000 output tokens, bucketed by turn position since a fresh session start), re-derived from the current corpus every run — never by scaling the turn's actual observed dollars, which already embed both the model-price gap and the context-growth gap. The curve is derived from the corpus's own Sonnet-anchored sessions specifically, not pooled across model families: the Opus/Sonnet per-turn-position cost ratio varies across turn-position buckets rather than sitting at a fixed multiple of the vendor price ratio, so a family-pooled curve mis-prices this arm. Falls back to the pooled corpus only when the Sonnet-anchored slice in scope has no priced output tokens to derive a curve from.

**Flags.**
- `--projects GLOB` / `--this-repo` — project directory scope (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--config-dir DIR` — additional Claude Code config directory to scan (repeatable), same contract as `cost`'s own `--config-dir`: composes with `--this-repo`, and `--no-redact` is refused once this puts more than one root in scope
- `--since Nd` — limit to sessions with a first timestamp in the last N days (e.g. `35d`); whole-session scope, not per-turn — a post-boundary turn sequence's own turn-position indexing depends on the session's full turn sequence staying intact
- `--no-redact` — this report's output is aggregate-only (no project names, session IDs, plan text, or `planFilePath`), so `--no-redact` has no effect on its content, but it still prints the `DO NOT PUBLISH` banner and enforces the same multi-root refusal as `cost`, for CLI parity

**Sample output (synthetic, illustrative counts only).**
```
## Plan boundary report (last 90d, generated 2026-08-16)

Sessions scanned: 340
Opus-anchored: 58
  No plan boundary detected: 12
  Boundary is the session's final main-thread turn (excluded, no post-boundary work): 1
  Plan-boundary sessions repriced: 45

Post-boundary main-thread turns repriced: 5,805
Post-boundary output tokens repriced: 6,340,000

Arm                            $
------------------------------------
A: continue on Opus         1,205.40
B: switch to Sonnet           910.15
C: fresh Sonnet handoff       845.60
Arm B prices at claude-sonnet-5 rates.

## Work-inflation breakeven

How much extra Sonnet work (post-boundary turns/output tokens) the cheaper arm in each pair could absorb before its dollar advantage disappears -- the mitigation for the unverifiable assumption that Sonnet completes the same post-boundary work Opus did.
A vs B: B cheaper by $295.25 -- breakeven at +32.4% more work (~1,881 extra turns, ~2,055,000 extra output tokens)
A vs C: C cheaper by $359.80 -- breakeven at +42.5% more work (~2,468 extra turns, ~2,695,000 extra output tokens)
B vs C: C cheaper by $64.55 -- breakeven at +7.6% more work (~442 extra turns, ~483,000 extra output tokens)

## Ground truth: real model switch at boundary+1

Sessions with a real model change observed at boundary+1: 5 of 45
cache_miss_reason at boundary+1, for those sessions:
  model_changed: 4
  previous_message_not_found: 1
```

**Work-inflation breakeven.** For each arm pair, the cheaper arm's dollar advantage is expressed as a percentage: how much its own post-boundary turns/output tokens would have to grow, at its own observed $/turn rate, before that advantage closes to zero. Task-equivalence across models can't be verified from transcripts, so breakeven reports how much post-boundary work would have to grow before the cheaper arm's dollar advantage disappears — a sensitivity figure, not a verified claim.

**Ground truth: real model switch at boundary+1.** Counts the subset of repriced sessions where the turn immediately after the boundary shows an actually recorded model change (not a repricing arm — a real switch the operator or `/model` command made), cross-checked against that turn's own `cache_miss_reason` diagnostic field. Reported for context only; it is never fed back into Arm B's repricing formula above.

**Redaction.** Aggregate-only, like `rearm-backtest` and `cache-rebuild`: no per-session row, no plan text, and no `planFilePath` ever leave the boundary-detection walk — boundary records are consumed for type and position only.

**When to reach for it.** Decide whether an Opus-anchored session should continue past its own plan boundary on Opus, switch to Sonnet in place, or hand off to a fresh Sonnet session — see `docs/cost-levers-considered.md`'s entry on this measurement for the recorded verdict.
