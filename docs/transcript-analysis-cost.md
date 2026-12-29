# transcript-analysis.py reference: cost

These subcommands measure dollar spend, overall and per PR, and the per-branch review-round and subagent-spawn counts that go beside it in a PR body.

[`transcript-analysis.md`](transcript-analysis.md) holds the index of subcommand sections by file, and the shared rules, which include scope and publication safety.

## cost

**Purpose.** Price-weighted dollar cost by token class (cache read, cache write 5m/1h, output, input), model ID, context-at-turn bucket, and main-thread-vs-subagent thread, plus a top-N-sessions-by-dollars breakdown and an optional `--by-project` per-project breakdown. Every other subcommand in this toolkit is denominated in raw token counts; `cost` is the one that answers "which lever actually moves the bill," since cache-read is at most 0.1× base input while output is 5× — at least a 50× spread raw token counts erase. **Context-at-turn** is defined as `input_tokens + cache_read_input_tokens + ephemeral_1h + ephemeral_5m` tokens for a turn — the sum of everything read into context for that turn, excluding output.

Pricing is looked up per exact model ID (Sonnet 5 and Sonnet 4.6 price differently), derived from one base input rate per model plus the pricing page's stated multipliers (output 5×, 5m cache write 1.25×, 1h cache write 2×, cache read 0.1×, lower for the model IDs in `pricing._CACHE_READ_MULTIPLIER_OVERRIDES`). A model the pricing page prices by prompt length, such as Claude Haiku 5.5, takes its higher base rate on a turn whose context-at-turn crosses that tier's threshold, and `pricing._LONG_PROMPT_TIERS` holds the threshold and rate. Each model ID carries a re-verify-by date; when the current date is past it, a `STALE PRICING` banner prints inside the same output block as the dollar tables — never a separate log line a copy-paste of the tables could drop. An unrecognized model ID is never silently priced at $0: the full report gives it its own row and counts its tokens in the "Unpriced tokens" total, excluded from every dollar figure, and both render paths also print a loud `EXCLUDED SPEND` banner naming (full report) or counting (`--summary`) every such ID — except `<synthetic>` at exactly zero tokens, which has nothing real to report. A usage-bearing turn whose token fields are non-numeric or negative is excluded from pricing entirely rather than reaching `_price_turn`'s arithmetic, and counted in a `MALFORMED USAGE` banner (both render paths print the same counted wording, including `--summary`). Sidechain (subagent-dispatched) turns are priced — `cost` reads with `include_subagents=True`, unlike `audit-routing`'s main-thread-only scope, since subagent spend is real spend.

Two further multipliers apply on top of the per-model rate, read from the usage record itself rather than a per-model eligibility list: `usage.speed == "fast"` doubles every class's dollars (2×, the vendor's fast-mode rate), and `usage.inference_geo == "us"` multiplies every class's dollars by 1.1× (the vendor's data-residency surcharge). Both compose multiplicatively when present on the same turn (2.2× total) and apply regardless of whether the turn's model is actually eligible for fast mode or data residency — `speed`/`inference_geo` report the API's own settled outcome, not an echo of the request, so a turn that carries either field is trusted as-is.

Like `subagents` and `skill-pair`, `cost` calls `_warn_if_subagent_format_drift` after its own scan: a corpus with subagent spawns but zero `isSidechain` assistant turns read back prints a `WARNING` on stderr, since that signature means the `subagents/*.jsonl` split-file format has drifted rather than that no subagent work happened. Sessions that `cost` reads under the `cwd` filter (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`", "A session started in a directory above the repo") feed neither the spawn count nor the sidechain-turn count, because the filter can drop a session's subagent turns and keep its spawns. A drifted split-file format that shows only in such sessions therefore raises neither this `WARNING` nor the `PRICING INTEGRITY` line.

Under `--this-repo --summary --branches` without `--since`, `cost` skips parsing a session only when no `gitBranch` field in its transcript files holds a filtered branch name, as `cost-counts`, `skill-invocation` and `review-trace` do with `--branches` in the `--this-repo` scope. When `~/.claude/transcript-config-dirs` declares no root beyond the active account, a `cost` figure in doubt can be checked against `cost`'s full report run with the same `--this-repo --branches`, which never skips a session.

Detail of the `PRICING INTEGRITY` narrowing, the spawn-side re-read and the other effects of the skip:

- In that mode the `PRICING INTEGRITY` banner narrows on both canary sides: usage drift, and spawns with no subagent turn. The usage-drift side reads only the sessions `cost` parses, so a usage-drift warning in a parsed session still raises the banner. The spawn side can stay silent when the parsed sessions hold no spawn, even if a skipped session holds spawns with no subagent turn.
- The spawn-without-subagent-turn re-read runs when the parsed sessions hold spawns but no subagent turn. It drops the spawn-side `WARNING` and banner trigger if any admitted session holds a subagent turn.
- That re-read parses the admitted sessions again, skipped ones included, up to the first one that holds a subagent turn.
- `cost` and `cost-counts` print their non-contiguous-merge NOTICE and usage-drift WARNING lines only for the sessions they parse.
- The skip test applies to archived sessions too, and opens the newest generation of the archived copy. A live session the test skips therefore never lets its archived copy through unfiltered.

`skill-invocation` and `review-trace` skip no session outside the `--this-repo` scope, such as under an explicit `--projects` glob or `review-trace`'s machine-wide default. Under `--this-repo`, none of the four skips when the `--branches` filter lists a `?` entry, because `review-trace` prints `?` for an event with no attributable branch. In the other three commands a `?` entry matches no session.

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`, all projects)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`"); mutually exclusive with `--projects`
- `--branches B1,B2,...` — filter to specific branches (default: all). Per-record, not per-session: a single session routinely spans branches, so a session-level filter would misprice it in both directions. A subagent record's own literal `gitBranch` is not what `--branches` filters on — see `docs/transcript-analysis-attribution.md` § "Subagent attribution". A main-thread record tagged `HEAD` can count toward a branch — see `docs/transcript-analysis-attribution.md` § "Detached-`HEAD` attribution". A session's leading default-branch records count toward the first branch it enters — see `docs/transcript-analysis-attribution.md` § "Pre-branch default-branch attribution".
- `--config-dir DIR` — additional Claude Code config directory to scan (repeatable), on top of the default corpus already described in `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file" (the active profile plus every root declared in `~/.claude/transcript-config-dirs`). Each `--config-dir` extra must also contain its own `projects/` subdirectory or the run is rejected. Composes with `--this-repo`: its admission rule is root-independent, so `--this-repo` unions across the default corpus and every `--config-dir` extra the same way it does under the declared-roots file alone. Refused together with `--no-redact` (more than one root in scope would put one profile's real project names into a report meant to also cover another).
- `--by-project` — add a per-project cost breakdown, keyed on (account root, project family); composes with both `--projects` and `--this-repo`. Project dirs that differ only by a `--claude-worktrees-<branch>` suffix collapse into a single family row instead of fragmenting per branch. When `--config-dir` puts more than one root in scope, each row also carries an `Account` column using the same `account-N` labeling the per-root scan-summary lines use. Under `--no-redact` (single-root only — see below), the Project column shows the raw, suffix-collapsed directory name instead of a `private-project-N` placeholder, same as every other section of this report. Refused together with `--summary`.
- `--since Nd` — limit to turns with timestamp in the last N days (e.g. `30d`). When given, each scanned root's actual earliest live in-scope turn is tracked (regardless of the filter) and compared against the requested window start: a root whose earliest live turn is more than a day newer prints its own `WARNING: cost: <root>: earliest live turn found is …` line, naming that date and the requested window start, so a corpus that starts partway through the requested window is visible instead of silently under-reporting. A root with archived dated turns and no live one prints `WARNING: cost: <root>: no live turn found …` instead (see `docs/transcript-analysis.md` § "Archived transcripts"). One warning per short root — a well-covered root never suppresses a sibling root's own warning.
- `--top N` — maximum per-session rows in the top-N-by-dollars section (default: 20)
- `--no-redact` — emit real project names and session IDs instead of anonymized labels. `cost` is **redacted by default** (the opposite default from `audit-routing`) since its documented purpose includes producing text for public issues; never publish `--no-redact` output. Refused whenever more than one root is in scope, and refused together with `--summary`.
- `--summary` — a distinct, aggregate-only rendering mode meant to be embedded directly in a PR body (see the `pr-description` skill's PR body cost block). Requires `--this-repo` and refuses any other scope flag, including a non-default `--projects` glob — every project-directory slug is absolute-path-derived and therefore starts with `-`, so a glob like `-*` would otherwise be machine-wide despite not being the literal default `*`. Resolves to the active config dir only, skipping the declared-roots union entirely — see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file". Also refuses `--by-project`, `--no-redact`, and `--config-dir` in combination — each drives an identity-bearing code path (`## Cost by project`, raw labels, multi-root scan-summary lines) `--summary` structurally never reaches. Separately, it refuses outright (exit 2) if more than one root is ever in scope when `--summary` is set — this guard is load-bearing for `--summary`'s scope guarantee, not incidental dead-code protection: root resolution is enforced at the CLI boundary, but any direct caller of the report function (this module's own tests included) bypasses that boundary, so the multi-root guard is what actually keeps a direct call's aggregate scoped to one account. It never builds or reads the redact map, never prints the `DO NOT PUBLISH` banner, and never emits a per-root raw-path label. It prints, in order, a one-line `Scope:` caption and a small scan-coverage GFM table (see `docs/transcript-analysis.md` § "Terms" for what each column counts). The caption echoes the `--branches` value, and a branch name is a disclosed field — see "The disclosed fields are not neutral" below. The table replaces the full report's per-root `cost: account-N: scanned …` diagnostic. An `Of those, unreadable` column appears only when nonzero. It still prints the zero-scope `WARNING`, since both are identity-free under single-root `--this-repo` scope and are what make an empty or under-scanned corpus visible. That `WARNING` fires only when no transcript is scanned. When no turn was priced and the `--branches` filter left turns out, it also prints one fixed `NO PRICED TURNS` line, which names no branch and no count. Under the branch prefilter, a skipped session cannot say whether it held a turn, so with no turn priced `cost` re-reads the skipped sessions and prints the line when one holds a usage-bearing assistant turn. The line also covers the block's counts: a zero review-round or subagent-spawn count does not show that none ran. It prints a second fixed line, `TURNS ON NO BRANCH`, also without a branch name or count, when a session with priced turns in the totals also has `HEAD` turns that `docs/transcript-analysis-attribution.md` § "Detached-`HEAD` attribution" leaves on no branch. A turn left out under a named branch does not trigger it. Nor does a `HEAD` turn in a session with nothing priced, so the line's absence does not show that the totals are complete. The full report prints its `## Branch-filter exclusions` table instead. Prints a loud `EXCLUDED SPEND` banner, counting (never naming) every unrecognized model ID, only when there is real excluded spend to report — silent on an all-priced corpus, unlike the full report's own unconditional per-model unpriced breakdown. Carries the `STALE PRICING` banner in the same block as the dollar tables, same as the full report. The list-price caveat leads this block as a GFM `> [!IMPORTANT]` alert, unlike the full report's plain sentence. It renders correctly only when the consumer embeds the stdout unfenced — see `` `claude-skills/skills/pr-description/SKILL.md` § "Cost section" `` for that rule.
- `--share-only` — renders four dimensionless percentage-share tables (`Class | Share`, `Model | Share`, `Thread | Share`, `Bucket | Share`) and nothing else. These four tables never carry a `$` column, a `Tokens` column, or a grand-total row. The mode exists to keep raw pooled dollar and token absolutes out of the agent's context on a private wider read. Nothing it prints is publishable under the bar (`docs/private-project-redaction.md` § "Publishing a tooling measurement"). The alternative today is running the full report and hand-copying only the percentage. It composes with `--config-dir`/multi-root scope: mixed-corpus multi-root is exactly the case this mode exists to serve, so it is never refused here. Its own `EXCLUDED SPEND` banner variant states only that some spend was excluded, with no count at all — not even the model-ID count `--summary`'s own variant names — since that scope is wider than this repository on one account. Its `MALFORMED USAGE` banner variant drops its own turn count for the same reason, where every other render path's variant names one. It is not available on `cost-trend`: `cost-trend`'s rows are per-ISO-week, a calendar-anchored series over a corpus this wide, and a wider corpus is not published at all, share-only or not (`` `docs/private-project-redaction.md` § "A wider corpus goes to the owner, never into a public artifact" ``).

  Refuses, exit 2 on stderr:
  - A non-default `--projects` glob — a percentage-share profile computed over one project is a per-project figure by construction, barred regardless of dollar/token content.
  - `--by-project` — a per-project figure is barred outright by the repo-root CLAUDE.md rule against a per-project, per-account, or per-engagement dimension.
  - `--no-redact` — it would reintroduce project labels and session IDs into output whose whole purpose is publishability.
  - `--summary` — already scoped to this repo on one account, so suppression buys nothing and the combination has no consumer.
  - `--top` — it selects rows for the top-N-by-dollars table, which sits entirely after the early return and is never rendered under `--share-only`; a dead combination, not a silent accept.

  Suppressed rather than refused, since multi-root composes: the `## Cost by account` section, the `## Top N sessions by dollars` table, the per-model unpriced-token detail block, and the `## Branch-filter exclusions` diagnostic. `## Cost by project` is not in this list — it only ever prints under `--by-project`, which `--share-only` refuses outright above, so that section is foreclosed by a refusal rather than reachable-but-suppressed.

**Per-account breakdown.** When `--config-dir` puts more than one root in scope, the full report (not `--summary`, which refuses `--config-dir` outright) also prints a `## Cost by account` section: one `### account-N` block per scanned root, each carrying its own token-class and model-ID tables scoped to that account's own spend. No separate flag — it auto-appears whenever more than one root is in scope, the same way `edit-format`'s own per-account breakdown does. Each account's own token-class and model-ID tables let a reader see e.g. "account-2 is 100% Sonnet, never Opus" that a combined total alone would hide. It is designed to be shareable under the same multi-root contract as `--by-project`'s own redacted `account-N` labeling — no raw project name or config-dir path is ever printed in this section.

Redacted project labels (`private-project-N`, `account-N`) and the printed corpus fingerprint are **not comparable across two report runs built from different declared-roots files** — a changed corpus (a new session, a removed project dir, a different declared-roots or `--config-dir` set) can renumber every ordinal. Two runs built from the *same* declared-roots file, even from different active profiles, assign the same ordinal to the same physical root and stay comparable — see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file". This comparability guarantee excludes `cost --summary`: it always resolves to one root, so its `account-N` for the active root is not guaranteed to match the ordinal a full (non-`--summary`) run built from the same declared-roots file assigns that same physical root. Treat a run's redacted output as self-contained unless you know the roots file behind it is unchanged; never diff `private-project-3` between two runs without that guarantee and assume it names the same project.

**The disclosed fields are not neutral.** `--summary`'s output is aggregate-only, but "aggregate" does not mean "safe to publish by default": session count and priced-turn count signal how much engagement went into a branch, per-class token volume signals how long that engagement ran, and per-model-ID dollars discloses which models are in use; the branch name in the `Scope:` caption is a disclosed field too. The figures can also include other repositories' work and context, because the scope is matched by directory path (see `docs/transcript-analysis-attribution.md` § "Limits", the `Scope:` caption bullet). The same PR body's `cost-counts` subsections (below) add per-review-skill round counts and per-agent-type spawn counts, both bare integers with no dollar figure attached. That is the intended read for an account that opts into publishing it (see `pr-description`'s PR body cost block and `docs/hooks.md`'s `pr-cost-disclosure` entry) — it is not a property of the output format itself, and an account enabling the sentinel for an unrelated reason should not assume these fields are harmless to expose.

`--summary`'s `Scope:` caption echoes the `--branches` filter in one of four shapes:

- `branch X`: one branch.
- `branches a, b`: several branches, sorted.
- `all branches`: `--branches` is absent or empty.
- `no branches`: `--branches` held only empty segments such as `","`.

The echo carries these hazards:

- The echo is unescaped. A comma in the name splits it into separate entries.
- `pr-cost-section.sh` takes the name from the local git HEAD (`git rev-parse --abbrev-ref HEAD`).
- That name is usually the PR's own head ref but can differ from the pushed head ref, for example after `git push origin local:remote`.
- Git's ref-name rules (`git check-ref-format`) bar ASCII whitespace and ASCII control characters, so the name contains no newline and the echo stays on the single `Scope:` line of the body's source text.
- A ref name containing non-UTF-8 bytes is legal in git, and its outcome depends on the locale. Under strict UTF-8 stdout the caption print raises and the wrapper exits 3, so the cost block is omitted. Under `LC_ALL=C` or `PYTHONUTF8=1` the raw byte is emitted.
- Everything else git allows renders as-is. Examples, not an exhaustive list: HTML tags, `@user` and `@org/team` mentions, bare `www.` and email autolinks, non-ASCII invisible or line-separator characters, and long names.
- A hand-typed `--branches` value is not covered by the publication pre-clearance, so review hand-run output before pasting it into a public artifact.

**Sample output (`--summary`, synthetic, illustrative counts only).**
```
> [!IMPORTANT]
> Computed locally at API list price — this is a compute estimate, not an invoice, and may not match what your plan or contract actually bills.

Scope: this repository (matched by directory path), branch my-feature-branch. This account only, all time.

| Transcript files scanned (before branch/date filters) | Of those, unreadable | Sessions with priced turns | Priced turns |
|---|---|---|---|
| 2 | 1 | 1 | 2 |

MALFORMED USAGE — 1 usage-bearing turns had non-numeric or negative token fields and were excluded from the figures below.

EXCLUDED SPEND — the dollar figures below leave out 2,440,000 tokens across 2 unrecognized model IDs. Ask the PR author to run the full report locally to name them, add each base rate, and re-run.

### Cost by token class

| Class | $ | Share | Tokens |
|---|---|---|---|
| cache_read | 12.90 | 47.8% | 51,000,000 |
| cache_write_5m | 4.50 | 16.7% | 1,800,000 |
| cache_write_1h | 2.50 | 9.3% | 250,000 |
| output | 6.45 | 23.9% | 510,000 |
| input | 0.65 | 2.4% | 250,000 |
| **total** | **27.00** | | |

### Cost by model ID

| Model | $ | Share |
|---|---|---|
| claude-sonnet-5 | 17.50 | 64.8% |
| claude-opus-5 | 9.50 | 35.2% |

### Cost by thread

| Thread | $ | Share |
|---|---|---|
| main | 27.00 | 100.0% |
| subagent | 0.00 | 0.0% |
```
The `Of those, unreadable` column only appears when the count is nonzero; a fully-readable scan omits the column entirely rather than printing a zero.

**Sample output (full report).**
```
## Cost report (all time)

Computed locally at API list price — this is a compute estimate, not an invoice, and may not match what your plan or contract actually bills.

PRICING INTEGRITY — the transcript format may have drifted, so the figures below may be structurally wrong. Cause: usage drift, where records of one API call disagree on input or cache token counts. Re-run the report directly (not through pr-cost-section.sh) to read the drift diagnostic on stderr.


MALFORMED USAGE — 3 usage-bearing turns had non-numeric or negative token fields and were excluded from the figures below.


EXCLUDED SPEND — the dollar figures below leave out 1,800,000 tokens on unpriced model IDs: claude-example-9. Add each ID's base rate (source: https://platform.claude.com/docs/en/about-claude/pricing) and re-run.

## Cost by token class

Class                         $   Share         Tokens
cache_read                16.10   47.2%     59,000,000
cache_write_5m             4.50   13.2%      1,800,000
cache_write_1h             2.50    7.3%        250,000
output                    10.25   30.0%        650,000
input                      0.79    2.3%        280,000
total                     34.14

## Cost by model ID

Model                                     $   Share
claude-sonnet-5                       19.54   57.2%
claude-opus-5                          9.50   27.8%
claude-fable-5                         5.10   14.9%
claude-example-9                   unpriced  1,800,000 tokens

Unpriced tokens (unknown model IDs): 1,800,000

## Cost by context-at-turn bucket (input_tokens + cache_read_input_tokens + ephemeral_1h + ephemeral_5m tokens, 200,000 boundary)

Bucket                $   Share
<200k              0.00    0.0%
>=200k            34.14  100.0%

## Cost by thread

Thread                  $   Share
main                34.14  100.0%
subagent             0.00    0.0%

## Cost by project  (only with --by-project)

Project                               $   Share
private-project-1                 32.10   94.0%
private-project-2                  2.04    6.0%

## Top 20 sessions by dollars

Session          Proj                                  $
session-1        private-project-1                 32.10
session-1        private-project-2                  2.04
```
`PRICING INTEGRITY`, `MALFORMED USAGE`, and `EXCLUDED SPEND` each print only when their own condition fires — a healthy, all-priced, non-drifted corpus with no malformed usage shows none of the three banners, only the caveat sentence directly under the `## Cost report` heading. `claude-fable-5` above is priced, not excluded — Fable rates are in the base table (see "Pricing" above) under the vendor's published API model ID, `[unverified]` against what Claude Code actually writes to `message.model` (see `pricing.py`'s rate-table comment); only a model ID with no table entry (`claude-example-9` here) triggers `EXCLUDED SPEND` and the trailing "Unpriced tokens" line.

**When to reach for it.** Rank workflow-efficiency levers by dollars instead of raw token counts before proposing an optimization — a metric denominated in output tokens alone (like `audit-routing`'s Sonnet-tier estimate) can headline 0.6% of spend while missing an 87%-of-spend context-cost problem entirely. Also the source of the redacted, aggregate-only tables that go into a public cost-audit issue — never publish the top-N-sessions section or any `--no-redact` output, both of which are real-project-identifying by construction. If that issue is filed via `gh issue create`, note that `deny-private-project-refs.sh` does not scan `gh issue create`/`gh issue comment` bodies at all — see `docs/private-project-redaction.md`'s "Known gaps" section — so this redaction is not backstopped by the hook on that publish path. Even a `--this-repo`-scoped, redacted table's `private-project-N` numbering is shaped by the operator's full local project corpus, not just this repo — see `_build_redact_map`'s docstring for the ordinal side-channel this implies. Observed wall-clock for a `--since 30d` run against this toolkit's own transcript corpus: ~10s with `--no-redact`, ~18s with the default redacted run — the redact-map first pass roughly doubles the time, since it fully parses every transcript once just to read a directory name (see `iter_sessions`' docstring; this is a known, deliberately deferred perf gap, not a `cost`-specific one).

---

## pr-cost

**Purpose.** Read or append a local, per-account ledger file (`$CLAUDE_CONFIG_DIR/pr-cost-ledger.tsv` by default, overridable via `PR_COST_LEDGER_PATH`) of per-PR AI-tooling dollar cost, joined against GitHub PR size via `gh` — the per-unit-of-shipped-work figure the weekly `cost-ledger` can't provide, since its rows are aggregate-only. Requires `gh`. See `docs/pr-cost.md` for the full row schema, the re-record contract, and the redaction caveats — this section covers only the essentials.

**Flags.**
- `--projects GLOB` / `--this-repo` — project directory scope (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`"). With neither flag the run reads this checkout's repo scope. An explicit `--projects` glob, `*` included, makes `--record` write `capture_scope=glob`. See `docs/pr-cost.md` § "Capture scope, rounds absence and earliest activity".
- `--config-dir DIR` — additional Claude Code config directory to scan (repeatable). Refuses (exit 2) whenever more than one root resolves, since this subcommand durably writes.
- `--record` — capture ledger rows for eligible merged PRs instead of reading. Requires the `pr_cost_recording` config key to resolve true (legacy-fallback mechanics: `docs/config-file.md`). The run reads the transcripts a second time to capture each PR's `review_rounds` cell. See `docs/pr-cost.md` § "`--record`'s capture" for when. A completed run exits 1 when any of these holds:
  - a row was recorded without its per-model breakdown;
  - the review-round pass or a cell's write-time check failed for a row this run recorded;
  - a `--force` re-capture was refused because it would lose captured review rounds;
  - an `--all-accounts` run skipped an opted-in account whose transcript archive refused (see `docs/transcript-analysis.md` § "Archived transcripts");
  - an `--all-accounts` run skipped an account whose opt-in cannot be used, or an opted-in account whose ledger path is inside a git working tree;
  - a head name that several same-repository merged PRs share was left unrecorded because its newest PR merged too recently.

  See `docs/pr-cost.md` § "Write-time check failures", § "The re-record contract", § "`--record`'s capture" and § "Refusals".
- `--pr N` — with `--record`, select PR N's head branch instead of every branch with local corpus activity. Read mode ignores it.
- `--machine-label LABEL` — narrows read mode's uncaptured-PR listing to one machine: an opaque token matching `^[a-z0-9]{1,8}$`. Refused (exit 1) together with `--record` — machine identity is generated and persisted automatically there (see `docs/pr-cost.md`'s "Machine identity").
- `--force` — with `--record` and `--pr`, append a correcting row for an already-captured PR instead of refusing, unless the guard detects a loss of captured review rounds (see `docs/pr-cost.md` § "The re-record contract").
- `--asof-window-days DAYS` — close-out window a merged PR must clear before it's eligible for capture (default `3`, a provisional placeholder — see `docs/pr-cost.md`).

**Default (read) output.** Every row currently in the ledger file, each ending in three per-skill round-count columns (`code-review-rounds`, `plan-review-rounds`, `ready-for-review-rounds`; `docs/pr-cost.md` § "The `review_rounds` cell" states what they count), followed by every merged PR with local-corpus activity that no row has captured yet — the gap between "recorded" and "still recoverable," mirroring `cost-ledger`'s own uncaptured-week listing. The uncaptured-PR listing reads the run's scope, the repo scope by default, and never names a fork PR or a PR with a guarded head, which `--record` records nothing for (see `docs/pr-cost.md` § "Default (read) output").

**Two modes, one opt-in key.** Both modes make only the `gh` calls that check authentication, confirm the repository and look up PRs, so read mode stays cheap enough to run often as a capture-trigger check. A failed lookup exits 1. Read mode prints that account's ledger rows first. `docs/pr-cost.md` § "`--record`'s capture" says which branch names the lookup sends to GitHub. `--record` is gated behind the `pr_cost_recording` config key precisely because it durably writes the at-rest data listed in `docs/pr-cost.md` § "Data" to an external file, unlike the weekly ledger's aggregate-only rows — `install.sh` prompts for both opt-in keys together.

**When to reach for it.** Run in read mode routinely to catch merged PRs about to age out of the local transcript window; run `--record` once a PR clears the as-of window to capture its row permanently before that happens.

---

## pr-cost-export

**Purpose.** Export every declared account's current `pr-cost` ledger rows — redacted, collapsed to one row per PR — to a single operator-named TSV. A pure local file transform over ledger files already on disk: makes no `gh` call and scans no transcript corpus of its own. See `docs/pr-cost.md`'s "Redacted cross-account export" section for the full grain and redaction contract; this section covers only the essentials.

**Flags.**
- `--out PATH` — required; the destination TSV. Refused if it already exists (never overwritten), and refused before any work when it names a missing directory. Any failure that would exit 1 before publish, such as a config fault, then exits 2 instead. There is deliberately no stdout fallback — stdout inside a Claude Code session is captured into that session's own transcript.
- `--config-dir DIR` — additional Claude Code config directory to scan (repeatable).

**Default output.** There is no read-mode/`--record` split like `pr-cost`'s — every invocation writes the export file, honoring each account's existing `pr_cost_recording` config key (an account whose key resolves false or unset contributes zero rows).

**When to reach for it.** Before a cross-account or cross-repo cost analysis that needs to leave the machine it was captured on, or before comparing per-PR cost figures across more than one declared account in one artifact.

---

## cost-counts

**Purpose.** Per-branch review-round and subagent-spawn counts, as two GFM subsections (`### Review rounds`, `### Subagent spawns`) meant for splicing directly into a public PR body -- counts only, no dollar attribution anywhere. `pr-cost-section.sh` calls this as a second, independently-degrading call alongside `cost --summary`, splicing its output between the dollar tables and the reproducibility trailer; a failed call substitutes a one-line caveat instead of changing the wrapper's own exit code.

**Flags.**
- `--this-repo` — required; there is no machine-wide or `--projects`-scoped mode
- `--branches B1,B2,...` — required at runtime (refused with exit 2 when absent, not an argparse-level requirement); a corpus-wide count is never a legitimate PR-body figure. Attribution follows the "Pre-branch default-branch attribution" and "Detached-`HEAD` attribution" blocks in `docs/transcript-analysis-attribution.md`. Under `--this-repo` it also skips non-matching sessions unparsed, unless the filter lists `?`, as the `--branches` skip paragraphs under `cost` describe.

Always scoped to the active account alone (`config_dir()/projects`), with no `--config-dir` flag of its own — a populated `~/.claude/transcript-config-dirs` contributes nothing here, unlike every other multi-root subcommand in this reference (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file").

**Scope caveats.**
- **Rounds are main-thread only; spawns are not.** A round reached only from inside a dispatched subagent is never counted, matching `review-round-cost`'s own main-thread-only round detection. A spawn made from inside a subagent's transcript is counted.
- **A `review-orchestrator` dispatch is a `code-review` round.** A main-thread `review-orchestrator` dispatch counts as one `code-review` round. The dispatch itself is one spawn, and so is each agent it dispatches in turn. A halted or never-run dispatch still counts as a round, unless one of this repository's gates denied it: see the "Rounds that end before a ledger append" bullet under `docs/transcript-analysis-reviewers.md` § "author-outcome".
- **Two different branch-attribution models, deliberately.** Round counts use `review-round-cost`'s own carry-forward branch attribution (the attributed main-thread branch of a round's opening record, carried forward when absent), except that `cost-counts --this-repo` adds the listed-worktree test of `docs/transcript-analysis-attribution.md` § "Detached-`HEAD` attribution". Spawn counts use `branch_attribution._attributed_branch`. Both apply the "Pre-branch default-branch attribution" and "Detached-`HEAD` attribution" blocks in `docs/transcript-analysis-attribution.md`, and they can still differ, for example on a round opened on a record with no `gitBranch` of its own, or when the tag changes inside one request.
- **The two tables render zero-count scope differently, deliberately.** The rounds table always prints all three `REVIEW_SKILLS` rows, zeros included, since a fixed three-row table of zeros is already the more explicit rendering of zero. The spawns table instead prints a `No subagent spawns found in scope.` sentence in place of a table when there is nothing to show, since an all-zero spawns table has no fixed row set to fall back on.
- **Every disclosed row is re-checked against the allowlist just before it prints.** Each non-withheld agent-type label is asserted, immediately before its own print, to be a member of `_repo_tracked_agent_type_names()` — independent of the disclosure-partitioning check above — so a future regression to a direct, unpartitioned label reuse fails loudly here instead of silently disclosing an untracked `subagent_type`.
- **A snapshot at render time.** Counts reflect this section's last render; a review round or subagent spawn that ran afterward is not included until the next `/pr-description` sync re-renders the block — the rounds caption states this explicitly, since a `ready-for-review` round routinely runs after the branch's last sync.

**Sample output.**
```
### Review rounds

Each invocation of a review skill, and each main-thread `review-orchestrator` dispatch, is one round, whether or not it produced findings, unless a gate denied it. Counts reflect this section's last render; a review round that ran afterward may not be included yet.

| Skill | Rounds |
|---|---|
| code-review | 3 |
| plan-review | 1 |
| ready-for-review | 2 |
| **total** | **6** |

### Subagent spawns

Counts recorded spawn calls in each session's main transcript and its subagent transcripts (not those nested in workflow directories), including agents dispatched by another agent, such as the reviewers a `review-orchestrator` spawns.

| Agent type | Spawns |
|---|---|
| code-writer | 4 |
| staff-sdet | 2 |
| (withheld — untracked agent type) | 1 |
| **total** | **7** |
```

**Redaction.** An agent-type name prints raw only when it is tracked in this repo's own `agents/` directory or is a Claude Code built-in (see `docs/transcript-analysis-activity.md` § "subagent-mix" for the built-ins-alone fallback). This is the same `_repo_tracked_agent_type_names` allowlist `subagent-mix` consults, but applied unconditionally here rather than only under multi-root. `subagent-mix` applies no allowlist check at all under a single scan root, printing every `subagent_type` raw there, while this subcommand is single-root by construction and always applies the check regardless. Every other value folds into one `(withheld — untracked agent type)` row rather than printing raw. No branch name appears anywhere in the output. This is strictly lighter disclosure than `review-round-cost`'s own per-round table in `docs/transcript-analysis-review-rounds.md` § "review-round-cost" — bare per-skill/per-agent-type integers, never a dated series — see that section's own Redaction paragraph for why a dated per-round dollar series is a materially stronger de-anonymization key than the aggregate counts here.

**When to reach for it.** This is the counts-only half of the PR-body Cost section `pr-cost-section.sh` embeds automatically — reach for it directly only to re-render or debug that section, or to check a branch's own round/spawn counts before drafting a PR description. For dollar figures use `cost --summary`; for a full per-round dollar breakdown (never meant for a public PR body) use `review-round-cost`.
