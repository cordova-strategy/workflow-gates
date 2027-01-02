# transcript-analysis.py reference: context cost

These subcommands measure what enters and re-enters the context: cache writes that rebuild it, whole-file `Read` results, and skills re-attached after a compaction.

[`transcript-analysis.md`](transcript-analysis.md) holds the index of subcommand sections by file, and the shared rules, which include scope and publication safety.

## cache-efficiency

**Purpose.** Per-thread (main/sidechain) cold-cache read-collapse census: assistant turn counts, `cache_read_input_tokens` and both `cache_creation` tiers, and cold-write volume/rate. `cost` buckets spend by token class only and never distinguishes a cold prefix re-write from an ordinary incremental append; `cache-efficiency` is the subcommand that draws that line, using the classifier validated in [`case-studies/cold-cache-attribution.md`](case-studies/cold-cache-attribution.md).

**Classifier.** A turn is **cold** when this turn's `cache_read_input_tokens` collapses more than `T = 0.50` below the prior turn's own prefix total (`cache_read_input_tokens` plus both `cache_creation` tiers) — read-collapse rule R2, adopted over the incumbent `cache_creation > cache_read_input_tokens` rule (R1) after scoring 100% true-positive / 4.5% false-positive against two ground-truth-constructed cache states, the maximum Youden's J across every threshold tested. A session/thread's first turn has no predecessor and is never classified cold — see the case study for the full validation. A cold turn's own `cache_creation` tokens (both tiers) are counted as that turn's cold tokens.

The prior-turn chain is scoped per source-file group (the main transcript, or one subagent file — `_read_session_file_partitioned`, not the flattened `--include-subagents` merge) and per `sessionId` within a group, mirroring `read-scope`'s own prompt-token growth chain: a subagent's own cache prefix is not continuous with the main thread's, or with a sibling subagent's, so comparing across that boundary would misclassify a fresh subagent dispatch's first turn as a cold re-write of an unrelated prefix. The chain also resets at each `compact_boundary` record, since the pre-compaction prefix no longer exists to collapse from.

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`, all projects)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`"); mutually exclusive with `--projects`
- `--config-dir DIR` — additional Claude Code config directory to scan (repeatable), same contract as `cost`'s own `--config-dir` (see `docs/transcript-analysis-cost.md` § "cost"). Refused together with `--no-redact`.
- `--no-redact` — this report's output is aggregate-only (no project names or session IDs), so `--no-redact` has no effect on its content, but it still prints the `DO NOT PUBLISH` banner and enforces the same multi-root refusal as `cost`, for CLI parity. Refused whenever more than one root is in scope.

**Per-account breakdown.** When `--config-dir` puts more than one root in scope, a `## Cache efficiency by account` section follows the global table: one `### account-N` block per scanned root, using the same `account-N` labeling `cost`'s and `edit-format`'s own per-account breakdowns use — never a raw project name or config-dir path.

Like `cost`, `subagents`, and `skill-pair`, `cache-efficiency` calls `_warn_if_subagent_format_drift` after its own scan.

**Sample output (synthetic, illustrative counts only).**
```
## Cache efficiency by thread

Thread          Turns             Read        Write1h        Write5m          ColdTok     Cold/Wr    Cold/Rd   ColdEvts     AvgEvt
main              812        6,000,000        400,000      2,600,000        1,500,000       50.0%      25.0%         10    150,000
sidechain         240          500,000              0      1,000,000          250,000       25.0%      50.0%          4     62,500
```
`Write1h`/`Write5m` are the two `cache_creation` tiers (1-hour and 5-minute ephemeral). `Cold/Wr` is cold tokens as a share of that thread's total write tokens (`Write1h + Write5m`); `Cold/Rd` is cold tokens as a share of that thread's total `Read`. `AvgEvt` is `ColdTok / ColdEvts`, `0` when `ColdEvts` is `0`.

**When to reach for it.** Answer "how much of this account's cache-write spend is a genuine cold re-write, versus an ordinary incremental append" before proposing a prefix-trimming or breakpoint-placement fix — `cost`'s own token-class table cannot separate the two. See the case study for what the validated classifier found: cold re-writes are real and large (60.6%–76.4% of cache-write tokens on the accounts measured there), but a harness-side fix is not guaranteed to exist for most of it — a 15-session wire-level-capture sample found roughly two-thirds of cold events unexplained by any transcript-visible signal.

---

## cache-rebuild

**Purpose.** Measure idle-gap prompt-cache TTL-expiry rebuilds: how much of the tail of large cache-write calls (`>=` a token threshold) is a full-prefix rewrite forced by a gap since the transcript's previous call outliving the vendor's 5-minute or 1-hour cache TTL — billed at the 1.25x/2x cache-write rate instead of the model's cheaper warm-read rate it replaces — and whether those gaps are concurrent-session switching or genuine idle breaks. Also splits rebuilds by origin (main thread vs. subagent) and prices the dollar delta a 5-minute-to-1-hour `cacheTtl` switch would make to subagent traffic specifically — see `.claude/plans/subagent-idle-gap-cache-rebuild-split.md`'s Approach section for why that delta is not simply the subagent share of the priced excess above. Reuses `cost`'s `_price_turn`, `_turn_rates`, `_cache_write_split`, and `_dedup_turns_by_request_id`.

**Flags.**
- `--projects GLOB` / `--this-repo` — project directory scope (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--config-dir DIR` — additional Claude Code config directory to scan (repeatable), same contract as `cost`'s own `--config-dir`: composes with `--this-repo`, and `--no-redact` is refused once this puts more than one root in scope
- `--since Nd` — limit to calls with timestamp in the last N days (e.g. `35d`). Default: `30d`.
- `--threshold TOKENS` — minimum cache-write tokens (`ephemeral_1h + ephemeral_5m`) for a call to count as a large rebuild. Default: `100,000`.
- `--no-redact` — this report's output is aggregate-only (no project names or session IDs), so `--no-redact` has no effect on its content, but it still prints the `DO NOT PUBLISH` banner and enforces the same multi-root refusal as `cost`, for CLI parity
- `--ttl-verdict` — also reports a per-root, per-bucket (main / everything-else) adopt/decline verdict on each bucket's live prompt-cache TTL, covering both the 5m-to-1h and the mirrored, inferred 1h-to-5m direction; see "TTL-verdict per-root analysis" below. Adds no new output when omitted.

**Sample output.** From a live `--this-repo` run against this repo's own transcript corpus (the header's root count below is elided to `R`, since a real value would disclose this machine's account cardinality), run without `--ttl-verdict` (see "TTL-verdict per-root analysis" below for that flag's own output format):
```
CACHE REBUILD SOURCES (this repo (N project dirs: L live, U unlisted); R roots)

## Cache-rebuild report (last 30d, threshold >= 100,000 cache-write tokens)

Calls scanned: 37,925
Calls writing >= 100,000 tokens: 97 (0.3% of calls)
Per-call write distribution: min=101,351  median=194,906  p90=380,770  max=667,554

## Cause breakdown

Cause                               Calls   Share
session start                           0    0.0%
idle 5m-1h                             19   19.6%
idle >1h                               43   44.3%
model switch                            0    0.0%
unexplained                            35   36.1%
excluded (timestamp anomaly)            0    0.0%

## Idle-gap concurrency split [unverified]

Classifies each idle-gap rebuild by whether any other transcript, in any
account, had a call inside the gap window. This is an association, not proof
the operator was attending that other session. [unverified]

                              Rebuilds     Excess $
Another session active              56        61.23
Everything idle (a break)            6         4.09
Total idle-gap rebuilds             62        65.31

## Idle-gap excess by account [account-level rows elided]

All idle-gap rebuild activity in this run was concentrated in a single account; every other declared account showed zero rebuilds.

## Idle-gap rebuilds by origin

Origin      Rebuilds     Excess $
main              41        51.88
subagent          21        13.43

## Subagent idle-gap cause attribution [unverified]

Sub-classifies the subagent row above (idle 5m-1h and idle >1h pooled,
so the rows below sum exactly to that row) by the last marker record
found in each gap's own window, scanning forward:
  - a tool_result for that call's own Bash tool_use -> waiting on own Bash call
  - a background-task notification -> waiting on background task
  - a coordinator message -> waiting on coordinator message
  - no marker at all -> unattributed
Last marker before the gap-closing call wins. 5m-1h $ restricts Excess $
to the idle 5m-1h band only, the band a cacheTtl switch could actually
rescue (idle >1h stays cold under either tier). Median cov. is the
median (marker_ts - gap_start_ts) / gap_seconds across each row's own
attributed candidates, not clamped to [0, 1]: near 100% means the
marker sits at the gap's end and the attribution is tight, a low value
means the marker landed early and most of the gap is still unexplained.
It renders n/a whenever the winning marker's own timestamp is missing
or unparseable, which never changes the cause itself. Main origin is
excluded from this sub-table because experimental.cacheTtl is a
subagent-frontmatter lever and cannot reach main-conversation
traffic. The main bucket's own lever is promptCacheTtl. A large
'unattributed' share means the marker taxonomy is incomplete, not that
the gaps are causeless -- a transcript records the marker the harness
delivered, never a statement of why the subagent was idle. [unverified]

Cause                             Rebuilds     Excess $      5m-1h $  Median cov.
waiting on own Bash call                11         9.23         9.23        97.7%
waiting on background task               7         2.93         1.74        99.7%
waiting on coordinator message           3         1.28         1.28        99.7%
unattributed                             0         0.00         0.00          n/a

## Own-Bash wait shape [unverified]

Sub-splits the 'waiting on own Bash call' row above (the three rows
below sum exactly to it) by the shape of the winning Bash tool_use's
own recorded command:
  - a sleep <number> in shell command position -> sleep-poll wait
  - any other recorded command -> other Bash wait
  - no command recorded (a Bash block with no input) -> no command recorded
Only the gap-closing call's own winning command is classified, so a
repeated 'sleep N; check' loop is classified once per gap it closed,
not once per sleep. The match is textual, with no shell parsing.
A quoted or heredoc-embedded sleep counts as a match, over-counting
the row below for text that only mentions sleep without waiting on
it. sleep $VAR (no literal leading digit) does not match,
under-counting the row below by missing a real sleep-poll wait. A
high share there points at no lever: see docs/cost-levers-considered.md's
'From background-slow-bash-calls.md' section. [unverified]

Shape                             Rebuilds     Excess $      5m-1h $  Median cov.
sleep-poll wait                          4         3.19         3.19        99.0%
other Bash wait                          7         6.04         6.04        97.5%
no command recorded                      0         0.00         0.00          n/a

## Cache-write tier switch delta (5m -> 1h), threshold-independent

W5m/X below accumulate over every in-scope call regardless of the
--threshold value above -- this is a different denominator than the
tail-only cause breakdown, and must not be divided into those figures.
X excludes idle >1h and pure-1h-tier writes: a 1-hour cache is also cold
past 3600s, so those rebuilds happen under either tier. Net$ is
savings-positive: what a 5m-to-1h cacheTtl switch would save (or cost,
if negative) against this origin's own traffic. The main row reads
zero because this corpus was captured while main traffic was on the
1h tier -- promptCacheTtl is unset for main (see
docs/design-decisions/main-bucket-prompt-cache-ttl-unset.md), so a
corpus captured today still shows the 1h tier here. The per-root
--ttl-verdict gate below, not this pooled, threshold-independent
row, is what actually decides a tier change.

Origin                W5m              X    Ratio       Net$
main                    0              0     0.0%       0.00
subagent      131,652,983      6,540,576     5.0%    -208.14

## Subagent per-dispatch dispersion (ex-post oracle bound)

Dispatches selected by their own realized ratio, which a policy fixed
before the dispatch cannot do -- a one-sided test for whether a
selective lever is excluded, never a validation that one would work.

Subagent dispatches (dispatches with any 5m-tier write): 886
Dispatches individually clearing their own break-even ratio: 15
Their share of per-dispatch subagent W5m (not the pooled row above): 6.9%
Net $ restricted to clearing dispatches: 6.09

  (0 of 131,652,983 pooled subagent W5m tokens landed in no dispatch group above -- an unpriced-model call, or an inline sidechain record inside the main transcript file, neither of which belongs to any subagent-file group; 0 here means the oracle bound above has exact W5m coverage, not merely assumed)
```

The `main` row's `W5m`/`X` are genuinely zero in this corpus: every main-thread cache write observed here landed on the 1-hour tier already, never the 5-minute tier — consistent with the vendor's own statement that subagents, not the main conversation, get the 5-minute tier by default on a subscription (`.claude/plans/subagent-idle-gap-cache-rebuild-split.md`, or the vendor's prompt-caching doc directly).

Each priced call uses the vendor's posted per-token rates for its own model.
The Excess $ figures throughout this report are therefore list-price estimates,
not the operator's actual bill, which may be discounted or contracted.

**Cause classification.** `session start` is a transcript's first call (no prior cache to have hit, never bucketed as idle). `idle 5m-1h` and `idle >1h` are TTL-expiry rebuilds — the only two causes that feed the concurrency split and priced excess below. `model switch` and `unexplained` are large writes inside the 5-minute TTL window that aren't gap-driven. `excluded (timestamp anomaly)` covers a missing or out-of-order timestamp pair (clock skew), kept as its own row rather than silently folded into an idle bucket.

**Idle-gap excess by account** prints only under a multi-root scope (`--config-dir` or a populated `~/.claude/transcript-config-dirs`), one zero-seeded row per account ordinal so a valid-but-empty root still renders instead of vanishing from the breakdown.

**Idle-gap rebuilds by origin** classifies each idle-gap rebuild as `main` or `subagent`, per record via the transcript's own `isSidechain` flag rather than by which source file it came from — an inline sidechain record living inside the main transcript file still counts as `subagent`. Unlike the by-account table above, this prints unconditionally (a corpus with no sidechain records at all still renders a zero-valued `subagent` row).

**Subagent idle-gap cause attribution** sub-classifies the `subagent` row above (pooling `idle 5m-1h` and `idle >1h`, so its four rows sum exactly to that row) by the last marker record found in each gap's own window, scanning forward:

- a `tool_result` for that call's own Bash `tool_use` → `waiting on own Bash call`
- a `[SYSTEM NOTIFICATION - NOT USER INPUT]` background-task record → `waiting on background task`
- a "The coordinator sent a message while you were working" record → `waiting on coordinator message`
- no marker at all → `unattributed`

Last marker wins, since the question is what released the subagent, and the last marker before the gap-closing call is by construction the one nearest that release. Each leg is self-scoped rather than filtered by origin:

- Bash leg: matches only a `tool_use_id` the prior call itself emitted.
- Meta legs: require both `isMeta` and `isSidechain` true on the record.

**`Median cov.`** is the median share of each attributed gap the winning marker covered (`(marker_ts - gap_start_ts) / gap_seconds`, not clamped to `[0, 1]`). Near 100% means the marker sits at the gap's end; a low value means it landed early and most of the gap is still unexplained. This measures attribution tightness only — a transcript records the marker the harness delivered, never a statement of why the subagent was idle. It renders `n/a` whenever the winning marker's own timestamp is missing or unparseable, which never changes the cause itself — only its covered-share disclosure. **`5m-1h $`** restricts `Excess $` to the `idle 5m-1h` band only, the only band a `cacheTtl` switch could actually rescue — `idle >1h` rebuilds stay cold under either tier. **Main origin is excluded** because `experimental.cacheTtl` is a subagent-frontmatter lever and cannot reach main-conversation traffic (see the switch-delta section below). The main bucket's own lever is `promptCacheTtl`, set in `~/.claude/settings.json`, where it carries forward across renders. A large `unattributed` share means the marker taxonomy is incomplete, not that the underlying gaps are causeless — the follow-up is another marker sweep, not a lever choice.

**Own-Bash wait shape** sub-splits the `waiting on own Bash call` row above into three rows — `sleep-poll wait`, `other Bash wait`, `no command recorded` — that partition the row and sum exactly to it, by pattern-matching the winning Bash `tool_use`'s own recorded `command` string:

- a `sleep <number>` in shell command position (after a separator, `do`, or start-of-string) → `sleep-poll wait`
- any other recorded command → `other Bash wait`
- a Bash block with no recorded `input` at all → `no command recorded`

The match is textual pattern matching, not shell parsing, so a quoted or heredoc-embedded `sleep` still counts as a match, over-counting `sleep-poll wait` for text that only mentions `sleep` without waiting on it. `sleep $VAR` (no literal leading digit) does not match, under-counting `sleep-poll wait` by missing a real one. A high `sleep-poll wait` share points at no lever; see `docs/cost-levers-considered.md`'s `From background-slow-bash-calls.md` section for why.

**Cache-write tier switch delta** answers a narrower question than the origin split above: not "what did subagent idle-gap rebuilds already cost," but "would raising subagent conversations from the vendor's default 5-minute cache tier to the 1-hour tier (`experimental.cacheTtl: 1h`) save money." `W5m` is every 5-minute-tier cache-write token in scope, and `X` is the subset of `W5m` written by a call classified `idle 5m-1h` — the switch's break-even is `X / W5m > 0.75 / (2 − r)` (`r` the model's own cache-read multiplier; ≈0.3947 for a default-rate model), because raising the tier also raises the write multiplier on every warm incremental write, not only on the rebuilds themselves. **`W5m` and `X` are threshold-independent** — accumulated over every in-scope call regardless of `--threshold`, not only tail calls — because the extra write cost a switch would charge applies to every warm 5-minute-tier write, tail-sized or not. This is a different denominator than the tail-gated cause-breakdown table above it; the two must never be divided into each other. `>1h`-gap and pure-1-hour-tier writes are excluded from `X`: a 1-hour cache is also cold past 3600s, so those rebuilds happen under either tier. **The `main` row reads zero only when every root's main traffic sits on the vendor's own default tier:** one hour under a Claude subscription within plan usage, five minutes otherwise. `promptCacheTtl` is unset for main (`docs/design-decisions/main-bucket-prompt-cache-ttl-stays-unset.md`). A corpus mixing billing regimes, or forcing a tier via an env var, will not read zero here. The per-root `--ttl-verdict` gate below, not this pooled, threshold-independent row, is what actually decides a tier change.

**Subagent per-dispatch dispersion** is an ex-post oracle bound, not a forecast: it selects individual subagent dispatches by their own *realized* `X`/`W5m` ratio, something no policy fixed before a dispatch runs could do (a policy can only pick agent *types* in advance, not outcomes). A pooled ratio below break-even can still hide dispatches that individually clear it; this bound answers whether a *selective* lever (raising `cacheTtl` only for chronically-idle-gap-prone agent types) is even worth investigating further — if this ex-post-best-case subpopulation still misses a decision floor, no selective policy built on it can either. A dispatch with `W5m = 0` (no 5-minute-tier writes at all) has an undefined ratio and is excluded from the clearing count and the W5m-share denominator. "Their share of per-dispatch subagent W5m" is denominated against the sum of *per-group* `W5m` figures, not the pooled `subagent` row in the table above — the two can diverge (an unpriced call, or an inline sidechain record inside the main transcript file, contributes to the pooled row but to no dispatch group), which is exactly what the trailing coverage-disclosure line measures: the pooled-subagent-`W5m` tokens that landed in no dispatch group at all. A value of 0 there means the oracle bound has exact `W5m` coverage; a non-zero value means the bound is missing some subagent-origin volume, biased toward under-counting rather than over-counting the selective-lever case.

**TTL-verdict per-root analysis** (`--ttl-verdict`) prints last, after the dispersion section above, and adds a per-root, per-bucket break-even verdict for each bucket's own currently-live TTL tier — main and everything-else scored independently. A root is *consistent* for a bucket when its dominant tier's share of `W5m + W1h` clears `_CACHE_REBUILD_TTL_DOMINANT_TIER_SHARE_MIN` (0.900, engineer-set, no vendor grounding). A root below that share (near-tie) or with both `W5m` and `W1h` zero (no data) is excluded from that bucket's verdict entirely, not counted toward either direction. A dominance-resolved mixed root feeds only its own dominant tier's accumulators into the verdict. The minority tier's own volume is excluded from both the net and the margin denominator. This is why the threshold must sit strictly above 0.5 and below 1.0 rather than at either extreme. A consistent 5m root is scored against the switch-delta section's own break-even (`X / W5m > 0.75 / (2 − r)` ≈ 0.3947 for a default-rate model); a consistent 1h root is scored against its algebraic mirror, **`Z / W1h < 0.75 / (1.25 − r)` ≈ 0.6522** for a default-rate model (`r` still the model's own cache-read multiplier), where `Z` is the read-token volume served during a gap in `[300, 3600)` seconds that a live 1-hour tier serves as a warm read — dropping to the 5-minute tier pays off only when that read volume is small relative to `W1h`. `Z` also counts an in-band call whose own write is purely 1-hour-tier, which `X` excludes, since a live 1-hour tier serves that call's read regardless of what it wrote. Unlike `X`, which is a directly observed rebuild, `Z` is inferred: `cache_read_input_tokens` carries no tier split and cannot represent partial-prefix survival, so it estimates the rescued volume rather than observing it.

Each consistent root's own net-dollar margin must clear at least 10% of that root's own dollar-equivalent write volume (priced at each turn's own rates, the same ones the net carries: the fast-mode and US-inference-geo multipliers and, for a model priced by prompt length, the higher base rate a turn takes over that model's threshold), and it must clear at **two boundary points, not one** — the vendor-grounded 300-second idle-band lower bound, and a stricter 60-second alternative (the vendor's own illustrative margin a 4-minute-streaming response leaves inside a 5-minute TTL) — since the transcript's own timestamp isn't documented as request-start, a bias that pushes both `X` and `Z` toward favoring the 5-minute tier. A root's margin must clear at both points to count as clearing at all; clearing at only one is the same as not clearing. Every consistent 1h root also runs a zero-price raw-token tiebreaker (`Z` against `W1h` directly, no margin), which must agree with the dollar accounting's own direction — including the wash case, `Z == W1h`, counted as a disagreement and never a tie — or the root doesn't clear regardless of how comfortably its dollar margin cleared alone. A consistent 5m root has no meaningful raw-token comparison in the opposite direction and runs no tiebreaker at all; its `clears` is decided by the dollar margin alone.

The report prints one `Root`/`Tier`/`W5m/W1h`/`X/Z`/`Net$`/`Favors`/`Clears`/`Share` table per bucket, one row for *every* root labelled by redaction ordinal, not only the consistent ones. `Share` is the dominant tier's share of that root's `W5m + W1h`, rounded to 3 decimals. A consistent root's first seven columns behave as before and `Share` reads `1.000` for a pure root or a share at or above the dominance threshold for a mixed one. An excluded root's row still prints: `Clears` names the reason instead of a boolean, using a whitespace-free token — `excluded(near-tie)` when the dominant tier's own share falls below the threshold, or `excluded(no-data)` when both `W5m` and `W1h` are zero. The two excluded row shapes render their remaining columns differently:

- A near-tie root's `Tier`/`W5m/W1h`/`X/Z`/`Net$`/`Favors` report its own *dominant* tier's accumulators and direction (display only — it still does not count), with `Share` at that tier's own share.
- A no-data root shows `Tier=none`, zero counts, `Net$=n/a`, `Favors=--`, and `Share=n/a`.

Neither excluded shape ever reaches the consistent-5m-root count, the consistent-1h-root count, or the bucket's own verdict. The table is followed by the consistent-5m-root count, the consistent-1h-root count, the excluded (near-tie-or-no-data) count, and a per-bucket verdict:

- **adopt** (every consistent root favors the same direction and clears)
- **decline** (every consistent root agrees on direction but at least one fails its own margin or boundary check, or a consistent 1h root's tiebreaker disagrees)
- **roots disagree** (consistent roots favor opposite directions)
- **no verdict** (the bucket has zero consistent roots)

A consistent root that favors the tier it already runs never clears, since its margin measures the savings from switching away from that tier. A bucket whose consistent roots all run the same tier and all favor staying on it therefore returns `decline`: no root has a switch to make, rather than a switch whose evidence fell short.

**Two-slice cross-check.** For any root with both `W5m > 0` and `W1h > 0` — whether it cleared the dominance threshold or was excluded as a near-tie — the table is followed by a `tier-split account-N: 5m-slice favors T, 1h-slice favors T (agree|disagree)` line naming each tier's own accumulators' favoured direction, using the same net-sign rule the consistent-root reduction itself uses. This line is informative only: it never feeds `root_inputs`, never reaches the bucket's verdict, and never changes the consistent-5m-root, consistent-1h-root, or excluded-root count. Counting a root-slice instead of a root would change the unanimity unit the verdict rests on.

A discrepancy between the gap-derived `idle 5m-1h` classification and the vendor's own `cache_miss_reason` signal, for every call so classified, prints as a disclosed count — it never overrides the gap-derived classification either accumulator uses.

**Rule of thumb.** At list `claude-sonnet-5` rates ($2.00/MTok base input), the per-token excess is the gap between the cache-write rate and the 0.1x warm-read rate it replaces: 1.15x base for a pure 5-minute-tier rebuild (roughly $1 per 435k tokens abandoned and rebuilt) and 1.9x base for a pure 1-hour-tier rebuild (roughly $1 per 263k tokens — costlier per token, since the 1-hour cache-write multiplier is wider). Neither figure converts a `cache-rebuild` dollar total to tokens, because a total can mix both tiers and several models.

Wall-clock scales with corpus size: this doc's own sample run above (`--this-repo`, across every declared root, ~37.9k calls scanned) took ~36s. A full machine-wide scan is correspondingly slower — ~3 minutes was observed in an earlier run against a ~165k-call corpus spanning every declared root.

Each session's file is read twice — once by the shared scope iterator, once more to recover the per-group (main thread vs. subagent) boundaries classification needs to avoid comparing timestamps across unrelated conversations — the same tradeoff `read-scope` already accepts for the same reason. `--since` only gates whether a threshold-crossing call is counted into the report, never whether it can see its own prior turn. See `_cache_rebuild_report`'s own docstring for how the concurrency check avoids re-scanning per gap.

**When to reach for it.** Answer "how much does idle-gap cache rebuild cost, and is it caused by switching between concurrent sessions or by real breaks" — see `docs/cost-levers-considered.md`'s entry on the killed cache-invalidation hypothesis this subcommand was built to re-test.

---

## read-cost

**Purpose.** What share of spend whole-file `Read` results account for, split by main thread and subagent agent type, and how much of that a hook denying large whole-file reads could reach (see `docs/design-decisions/large-read-gate-declined.md`). It is a measurement of where read tokens sit in the cache, not of what any one read cost to produce.

**Flags.**
- `--this-repo` -- required. The command exits 2 without it and refuses any `--projects` scope.

The command refuses a top-level `--config-dir` (exit 2). It has no `--config-dir` flag of its own and ignores `~/.claude/transcript-config-dirs`. It reads the active config dir's `projects/` directory (`$CLAUDE_CONFIG_DIR` when set, else `~/.claude`).

**Unit.** Cache-read-token equivalents. A read's weight is its estimated tokens (result characters // 4) times one 5-minute cache write plus one cache read per remaining turn in its context window. The class weights are `pricing.py`'s base multipliers divided by its cache-read multiplier (cache write 5m 12.5, cache write 1h 20, input 10, output 50), printed in the report header. One ratio applies to every model: `pricing.py`'s per-model cache-read exceptions, fast-mode multiplier and inference-geo multiplier are not applied, and there is no per-model price level. Billed spend uses the same weights on each turn's usage fields. Every share the command prints is therefore a share of token equivalents, not of dollars, so the main/subagent split moves with model mix.

**Windows and turns.**
- A context window is one transcript file: the main thread, or one `subagents/*.jsonl`.
- A turn whose usage has a token field that is not a non-negative integer is excluded from billing and counted as an invalid-usage turn. A later invalid record never replaces valid usage for the same `message.id`, so a turn whose last streaming record is invalid keeps the earlier record's usage, understates its output weight and is not counted as invalid. The invalid-usage count covers the turns billed in no window, whichever window is scanned first.
- A turn is one distinct assistant `message.id`. A subagent transcript counts as an agent, with its turns, only for turns the main window and no earlier subagent file counted, so a transcript repeated in a second file adds neither. A read's remaining turns run from its own turn to the end of the window, or to the first `system`/`compact_boundary` record at or after its turn.
- A read is edited later when an `Edit`, `Write`, `MultiEdit` or `NotebookEdit` names its path in the same turn or any later turn of its window.
- Tool ids and `message.id` usage are counted once across all files, so a resumed or forked session that repeats earlier records does not count twice. A tool id counts as seen only once its result is kept.

**Output.** Aggregates only: no path, session id or project name prints.
- A scope header naming the scope label, the active account and the working directory's repository, and stating that `~/.claude/transcript-config-dirs` was not consulted.
- Sessions, API calls, and the billed share of main thread versus subagents.
- A `skipped input:` line with the count of each unreadable input and of invalid-usage turns. A missing sidecar is not counted.
- The count of main-thread whole-file reads scanned.
- `repeated_reads_skipped`, on the `sessions=` line: Read calls skipped because their tool id was already seen. A re-read of a path is a new call, so it never counts here.
- Main-thread whole-file reads over 350 and over 800 lines, counted as numbered lines in the Read result text, not the file's own line count. A read of exactly 351 or 801 numbered lines is inside the 350-line or 800-line cohort. Each cohort is split by edited later or not: count, estimated tokens, median remaining turns, and share of total and of main-thread billed spend.
- Whole-file read calls and estimated tokens by size bucket (under 2000, 2000-4999, 5000 or more), main thread versus subagent.
- One row per tracked subagent agent type that has at least one scanned subagent transcript, read from the transcript's sibling `.meta.json` `agentType`, plus a `TOTAL` row. The first line of each row gives agent count, mean turns, share of total spend, whole-file read count and estimated tokens, `whole_file_weight_share`, and `all_read_weight_share`, which counts every kept Read result in the agent type's windows, partial reads included. A second line gives shares of the whole-file weight: reads of 2000 tokens or more (large), large reads never edited later, repeats of a path the same agent already read whole-file, paths the main thread read whole-file at any point in the session or a subagent window scanned before this one read whole-file (seen elsewhere), and the file kind (`instruction` for `skills/`, `agents/`, `rules/` paths and `CLAUDE.md`; `other_prose` for `.md`, `.mdx`, `.txt`; `code/other` otherwise).
- An agent type prints by name only when this repo's `agents/` directory tracks it or it is a built-in agent type (see `docs/transcript-analysis-activity.md` § "subagent-mix" for the built-ins-alone fallback). Every other type, and a transcript with no readable `agentType`, folds into one `(withheld — untracked agent type)` row. The `TOTAL` row includes the folded types.
- The `(withheld — untracked agent type)` row also holds agents whose `.meta.json` is missing, unreadable or has no `agentType`. It is followed by a line counting the unreadable ones.
- Subagent windows scan in file-name order, so when two subagent types read a path the main thread did not, file names, not which ran first, decide which one is credited `seen_elsewhere`. A read counted in `repeat_in_agent` is never also counted in `seen_elsewhere`.
- The `TOTAL` row sums subagent windows only, so its share of total spend is below 100%. The remainder is the main thread.

**Known limits.**
- Every read is weighted as one 5-minute cache write followed by cache reads, whatever tier or hit rate the turns actually had, so a read written to the 1-hour tier or written again after a cache miss is understated.
- A read first reaches the API on the turn after it is issued, as a cache write, and is a cache read only from the turn after that. The weight charges one cache read for the write turn as well, so it overstates each read with a remaining turn by one cache-read token per token. A read with no remaining turn is never sent in its window and is still charged a full cache write.
- Whole-file means no `offset` and no `limit`. `read-scope` also files a read with no `file_path` and a `pages` read in their own cohorts. `read-cost` drops a read with no path and judges a `pages` read by `offset` and `limit` alone, so the two commands can disagree on the whole-file count.
- `read-scope` and `read-cost` both skip `api-request-blob` records, which carry copies of request content. `read-scope`'s prompt-token growth never counted them, while every other `read-scope` figure did before the filter.
- A main transcript with no records is skipped without being counted, and its `subagents/` directory is not read, which understates the session count and every subagent figure under it.
- A subagent's partial read (with `offset` or `limit`) counts toward `all_read_weight_share` only, and a main-thread partial read counts toward no printed figure.
- A Read whose result is not plain text, such as an image, is left out of every figure, which understates read weight.
- A subagent file that repeats only some of an earlier subagent file's turns still counts as an agent, so the agent count and mean turns depend on file order in that case.
- When files repeat records, the first-visited copy (files visit in sorted path order) sets a read's remaining turns and edited-later, and, when its usage is valid, a turn's billed usage. A shorter copy understates read weight and can mark a later-edited read as never edited. A copy cut mid-turn understates that turn's billed weight. `repeated_reads_skipped` bounds how many reads are exposed, not how much weight is understated. A `seen_elsewhere` credit omits main-thread reads that a repeated copy skipped, so it is a floor.
- Edited-later counts an edit tool call whether or not it succeeded, so failed edits understate never-edited reads. It cannot see edits made through Bash or by another window, which overstates them.
- Main-file records flagged `isSidechain` are dropped from the main window, and no other window receives them. Their reads and billed spend appear in no figure. Because these are subagent records, the drop understates the subagent figures and the total-spend denominator but not the main-thread counts.
- Repeats and edited-later span the whole transcript file, while remaining turns stop at a compaction.
  - An edit after a compaction marks an earlier read as edited later, which understates never-edited reads.
  - A re-read after a compaction counts as a repeat.
  - A re-read after an edit of the same path counts as a repeat, and the re-read itself reads as never edited.

**Publication.** Publishes under `docs/private-project-redaction.md` § "This repository, one account". Publish only from this repository's own checkout, because `--this-repo` takes its worktrees from the working directory's checkout. It reads the active config directory's `projects/`, plus that account's archived transcripts for each removed worktree the admission rule admits (see `docs/transcript-analysis.md` § "Archived transcripts"). Any symlink under `projects/` is followed. Cite the command beside any figure. A new figure from it still takes the check in `docs/private-project-redaction.md` § "New figures against the grandfathered set".

**When to reach for it.** Answer "how much of spend sits in large whole-file reads, and in which agent types", for example to re-check whether the cost reopens `docs/design-decisions/large-read-gate-declined.md`'s decision. A run that reports `sessions=0` measured nothing and does not count toward that re-check, for example when the run was under an account that does not hold this repository's transcripts. `read-cost` has no date filter. Its figures cover every in-scope transcript Claude Code still retains. Claude Code deletes transcripts after `cleanupPeriodDays`, default 30 days, so the reopen check's 1% test is evaluated on the corpus retained when the command runs. `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`" states what that scope leaves out. It scans every retained transcript for this repository's worktrees, prints nothing between the header and the report, and can take several minutes. Reach for `read-scope` instead for the Read-call census by `offset`/`limit` shape.

## skill-reinjection

**Purpose.** How often Claude Code re-attaches each skill after a compaction, and how often it cuts the re-attached copy.

**Flags.**
- `--this-repo` -- required. The command exits 2 without it and refuses any `--projects` scope.

It reads the active config dir's `projects/` directory and follows any symlink under it. It counts the main thread only. It ignores `~/.claude/transcript-config-dirs` and refuses a top-level `--config-dir` (exit 2).

Sessions come from the working directory's repository, and skill names from the checkout whose copy of the script runs. A stowed copy counts as the checkout it is stowed from. From another repository's working directory, every printed figure, dates and cut-length range included, comes from that repository's sessions. From another checkout's copy, that checkout's skill names print.

**Counts.**
- Each compaction pairs with the first `invoked_skills` attachment after it and before the next compaction in the same session file. An unpaired attachment counts only as a scan gap.
- A compaction copied into a resumed or forked session counts once, with its attachment, by its `uuid`.
- **Re-attached** counts copies of a skill in paired attachments. **Truncated** counts those that end in Claude Code's truncation marker, matched as one fixed text.
- A copy over 20,000 code points without the marker records a scan gap. If Claude Code rewords the marker, a cut copy of 20,000 code points or fewer shows in neither Truncated nor a gap, so `truncated=0` does not show that nothing was cut.
- Most other `scan gaps:` counts are records, attachments or skill entries of an unexpected shape, which the counts skip.

**Output.** Aggregates only: no session id, project name, path or skill content.
- A skill prints by name only when this repository tracks it. A plugin skill prints as `<plugin>:<skill>` (unverified: no recorded plugin-skill attachment confirms that spelling). Every other name folds into one `(withheld — untracked skill)` row.
- "Tracks" means the running checkout's git index, so a staged or local-only skill prints by name too.
- Names match by attachment name alone, so a same-named copy from any source counts in its row and can set the range.
- The cut-length range gives the shortest and longest truncated copy in code points, UTF-16 units and UTF-8 bytes. Only tracked skill names set it. Each unit's extreme is taken separately, so one line's three numbers can come from different copies.
- When the tracked skills cannot be listed, every name is withheld and the range shows as unavailable. The causes are a failed `git` call, a copy of the scripts outside the checkout layout (see `docs/transcript-analysis-activity.md` § "subagent-mix"), and a checkout that tracks no skill.

**Known limits.**
- Claude Code deletes transcripts after `cleanupPeriodDays`, so counts span only the retained corpus. The first and last compaction dates, in UTC, bound the compactions and re-attached copies counted, not `sessions=`.
- Counts include each skill's copies whatever its size at the time, so they do not show which skills are over the cut today.
- A session is attributed by the directory it started in, not where its work happened. `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`" states other ways that scope takes in too little or too much.

**Publication.** Read `docs/private-project-redaction.md` § "This repository, one account", and its `skill-reinjection` bullet, before publishing a figure.

**When to reach for it.** To rank skills by their `truncated` count when ordering the work of shortening them. Re-sort the rows by `truncated`, since they print in `reattached` order.
