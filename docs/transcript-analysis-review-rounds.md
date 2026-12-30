# transcript-analysis.py reference: review rounds

These subcommands measure the review loop: whether a skill ran before each commit, what each session's review events were, how the user answered a review, and what review rounds cost.

[`transcript-analysis.md`](transcript-analysis.md) holds the index of subcommand sections by file, and the shared rules, which include scope and publication safety. Treat the output of a command in this file as unredacted and not for publication unless its section says otherwise.

## commit-gate

**Purpose.** Per-week gate-compliance: did a given skill precede each `git commit` in the same session? Detects `--no-verify` usage.

**Positional args.**
- `skill` — skill name to check (byte-equal match against Skill tool_use `input.skill`)

**Flags.**
- `--by-permission-mode` — split rows by `permissionMode`
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--exclude-projects GLOB` — exclude project dirs matching this glob
- `--branches B1,B2,...` — branch name filter (default: all). A whole-session filter on the literal `gitBranch`, so `docs/transcript-analysis-attribution.md` § "Pre-branch default-branch attribution" does not apply.

**Sample output.**
```
bin          sessions   turns  skill-inv  skill/1k commits  w-skill  wo-skill  no-verify
----------------------------------------------------------------------------------------
2026-W18           72   13920         97               7.0      166       86        80          0
2026-W19          202   24828        175               7.0      215      134        81          0
2026-W20          484   29588        216               7.3      230      134        96          0
```

`w-skill` = commits preceded by the skill in the same session. `wo-skill` = commits without it. `no-verify` = `git commit --no-verify` calls detected.

**When to reach for it.** Measure whether a review skill is consistently running before commits, and whether hook bypasses are occurring.

---

## review-trace

**Purpose.** Emit an ordered event timeline per session — skill invocations, hook denials, reviewer-agent spawns, and plan-architect consult dispatches not led by `MODE=consult-before-asking`.

**Publication.** Output is not publish-safe at the default scope; see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`". No run of this command is a publication instrument (see `docs/private-project-redaction.md` § "This repository, one account").

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, in every declared account unless a top-level `--config-dir` names one (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`" for what it admits and what its over-inclusions add to output). Over more than one declared root it is a wider read, and its output is not for publication. Together with a single top-level `--config-dir` it reads one account, which is the precondition for quoting output publicly.
- `--all-accounts` — read every account `~/.claude/transcript-config-dirs` declares, not the active account's alone. The output is not for publication (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file"). It changes nothing for `--deny-summary`, which already pools every declared account.
- `--branches B1,B2,...` — filter to specific branches. Attribution follows the "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`. Under `--this-repo` it also skips non-matching sessions unparsed, unless the filter lists `?`, as `docs/transcript-analysis-cost.md` § "cost" describes in its `--branches` skip paragraphs.
- `--since DATE` — inclusive start date (`YYYY-MM-DD`)
- `--until DATE` — inclusive end date (`YYYY-MM-DD`)
- `--deny-only` — restrict to sessions containing at least one hook denial
- `--deny-summary` — replace the per-session event listing with corpus-wide denial-count tables and a friction-kind breakout (see "`--deny-summary`" below)
- `--skill NAME` — restrict skill-invocation matching to one skill name
- `--omit-plan-review-spawns` — leave out reviewer rows whose `round=` reads `plan-review`, and print the rest without `round=`. `/ready-for-review`'s fidelity check reads this view through `skill-fidelity-report.sh`, because a spawn `/plan-review` made never satisfies a `/code-review` dispatch row. A run without the flag shows what the view left out.
- Scope is always the main thread plus every dispatched subagent's own transcript file, merged into one chronological stream — unlike `skill-invocation`, there is no flag to narrow this to main-thread-only. Each event's `thread` field (`main` or `sidechain`) marks which thread it came from.

Branch and model are resolved *per event* — not from the session's first record — so a session that moves from one branch or model to another attributes each event correctly, and `--branches` filters by that per-event value. A carried default-branch value recorded before the session's first real branch is credited to that branch, per `docs/transcript-analysis-attribution.md` § "Pre-branch default-branch attribution". An event whose branch or model cannot be resolved renders `?`.

`line_no` carries two meanings depending on the event's `thread`. For `thread=main` it is the real 1-based line of the main transcript file, accurate only when every earlier line in the file parsed as valid JSON — a malformed earlier line is silently skipped during parsing, shifting every later line's number down by one. For `thread=sidechain` it is only a position in the merged main+subagent stream, indexing no single file — those rows print `line n/a` instead of a number.

Each reviewer row prints `round=<skill>` between the subagent type and the parenthetical, naming the review skill whose round window holds the spawn; the `review-round-cost` section below defines the window. A `plan-review` window here also ends at that run's own `marker.sh deactivate plan-review` call, so a spawn after the call reads `round=?`. `review-round-cost`'s window does not end there, so it charges that spawn to the `plan-review` round. Only a main-thread spawn takes a label, and a nested invocation takes over the window. A `thread=sidechain` spawn, or a spawn outside every window, prints `round=?`.

For a session holding a reviewer spawn, `review-trace` can print pricing's `WARNING:` and `NOTICE:` lines on stderr. These are tooling diagnostics, not timeline rows.

**Sample output.**
```
REVIEW TRACE SOURCES (this repo (N project dirs: L live, U unlisted); 1 root (no ~/.claude/transcript-config-dirs declared))

### <config-dir>/projects/my-project/abc123.jsonl
branches=my-feature  models=opus,sonnet  skills=3  denials=1  reviewer-spawns=5  architect-consults=1
  [2026-05-20T10:15:00.000Z] line   45  skill        plan-review  (branch=my-feature model=opus)
  [2026-05-20T10:16:00.000Z] line   50  consult      plan-architect  (branch=my-feature model=opus)
  [2026-05-20T10:17:30.000Z] line   62  reviewer     staff-backend-engineer  round=plan-review  (branch=my-feature model=sonnet)
  [2026-05-20T10:17:31.000Z] line   63  reviewer     staff-sdet  round=plan-review  (branch=my-feature model=sonnet)
  [2026-05-20T10:17:45.000Z] line   n/a  reviewer     staff-sdet  round=?  (branch=my-feature model=sonnet thread=sidechain)
  [2026-05-20T10:45:00.000Z] line  120  denial       hook=  cause=behavioral  id=toolu_abc  msg='marker.sh invocation denied...'  (branch=my-feature model=sonnet)
  [2026-05-20T11:02:00.000Z] line  145  skill        code-review  (branch=my-feature model=sonnet)
```

The session above opened on `main`, then moved to `my-feature` partway through. `docs/transcript-analysis-attribution.md` § "Pre-branch default-branch attribution" credits its opening events to `my-feature`, so the header's `branches=` lists that one branch. `models=` still shows per-event model attribution, here opus for the opening events and sonnet for the later ones. The `thread=sidechain` row is a reviewer spawned from inside a dispatched subagent, which is why it reads `round=?`. Its `line` prints `n/a` rather than a number. Its timestamp still sorts chronologically alongside the main-thread rows around it.

**When to reach for it.** Audit which sessions hit hook denials (`--deny-only`), or compare review-skill activity before vs. after a convention landed using `--since`/`--until`. The timeline locates sessions; judging whether a review caught a material issue is a qualitative read. A `consult` row has two limits:

- It reports only that a plan-architect consult dispatch occurred on that branch, never which prescription site required it.
- It means the dispatch was initiated, not that it completed.

### `--deny-summary`

Replaces the per-session event listing with a corpus-wide census: three grouped tables plus a friction-kind breakout, aggregated across every session in scope rather than printed per session. Combine with `--deny-only`, `--branches`, `--since`/`--until` to bound the window the same way as any other `review-trace` run.

**Sample output** (synthetic, illustrative counts only).
```
Corpus window: 2026-06-24 to 2026-08-05

## Denials by hook/gate (14 total)

Hook/gate                                Count
-----------------------------------------------
worktree-enforcement                          6
marker-script-shape                           5
unmatched                                     3

## Denials by attempted command shape (14 total)

Shape             Count
-----------------------
git commit             5
marker.sh write        4
other                  3
git checkout           2

## Denials by hook/gate x command shape (14 total)

  Hook                                  git checkout  git commit  marker.sh write  other
  -----------------------------------------------------------------------------------------
  marker-script-shape                              0           0                4      1
  unmatched                                         1           0                0      2
  worktree-enforcement                              1           5                0      0

## Denials by hook/gate x cause (14 total)

  Hook                                behavioral  lib-source  input-parse  helper-proc  deny-encode
  -----------------------------------------------------------------------------------------------------
  worktree-enforcement                         6           0            0            0            0
  marker-script-shape                          4           0            0            1            0
  unmatched                                    3           0            0            0            0

## Friction events by kind (9 total)

Kind                     Count
-------------------------------
user-rejected                  5
automode-blocked               2
automode-unavailable           1
interrupted                    1

3 errored, non-gate tool result(s) predate the per-record denial-kind field's introduction (2026-07-20) and are excluded from the breakdown above — kind is structurally unmeasurable before that date, not zero.
```

- **The two marginal tables and the cross-tab.** "Denials by hook/gate" and "Denials by attempted command shape" are independent marginals over the same denial population `--deny-only` selects; "Denials by hook/gate x command shape" cross-tabs the two, since the marginals alone can't say which hook denied which command shape — a hook's row, read across the cross-tab's columns, is the only place that join is visible.
- **`other` and `unmatched` are open buckets, not errors.** A command shape falls to `other` when the denied command isn't a recognized `git`/`gh`/`marker.sh` invocation (or its subcommand-position token looks like a flag rather than a subcommand); a hook/gate label falls to `unmatched` when the denial message matches the general hook-denial signature but names no hook the classifier recognizes. Both buckets stay printed — a shape or label that needs adding to the classifier shows up as a nonzero count here rather than being silently absorbed.
- **The cause axis is a closed five-value vocabulary, with `behavioral` as the fallback.** `deny-encode` (`jq` missing, failed, or timed out, so the deny envelope itself couldn't be built), `lib-source` (`_lib.sh` failed to source), `input-parse` (the tool-input payload failed to parse), and `helper-proc` (such as `sed`/`tr`/`awk`/`grep` or a gate's repo-root `git` lookup missing, killed by the timeout backstop, or errored) are matched in that order against a fragment of the denial's message body; a message matching none of the four is `behavioral` — the agent tripped the gate, not the tooling underneath it.
- **Cause classification is best-effort, and an accidental miscount is not the same risk as a deliberate one.** An ordinary path or command that happens to contain a cause fragment mis-buckets one event by coincidence — the same kind of noise this toolkit's `_HOOK_DENIAL_SIGNATURE` detection layer already documents. Separately, an agent can deliberately plant a cause fragment such as `failing closed` inside a file path or command it controls, which moves its own gate-tripping denial out of `behavioral` in this table; the gate still denied in real time, the raw transcript record is unchanged, and `review-trace`'s own per-event `cause=` line on the default timeline recovers the individual event.
- **Friction events are a different axis from denials.** A `denial` event is a hook or `permissions.allow` block, matched by message text. A `friction` event is one of four other reasons a tool call didn't go through, read from the record's own `toolDenialKind` field: `user-rejected` (a permission prompt the user declined), `automode-blocked`, `automode-unavailable`, or `interrupted` (`[Request interrupted by user for tool use]`). A `toolDenialKind` value outside that four-value set prints as `other-kind` rather than being echoed raw. Friction events never change `has_denial`, the per-session `denials=N` header, or `--deny-only`'s session-selection — those three stay denial-kind-only. `--deny-summary` is the only surface that tallies friction into a table; without it, the default per-session timeline still renders a `friction` line for each one, but nothing counts them.
- **Combined with `--deny-only`.** Friction counts are tallied from a session's full event list before the `--deny-only` session filter is applied, so a session whose only events are friction (no denials at all) still contributes to the friction breakout even though `--deny-only` alone wouldn't select that session for the default timeline view.
- **Corpus window and the pre-regime caveat.** The printed window is the earliest/latest timestamp among in-scope events, after `--branches`/`--since`/`--until` are applied. `toolDenialKind` was not recorded on any transcript before 2026-07-20, so an errored, non-gate tool result timestamped earlier than that can't be classified into the friction breakdown at all. Those records are counted separately, on the line under the friction table, rather than folded into the breakdown as zero friction.

---

## judgment-pair

**Purpose.** Extract `(review-skill output, user response)` pairs from sessions where a review skill was invoked. For each matching skill invocation, locates the last main-thread assistant text turn before the next fresh user prompt (see `docs/transcript-analysis.md` § "Terms") or next invocation (whichever comes first), then captures the record at that window's end when it is a fresh user prompt. A task notification does not end the window. USER RESPONSE prints that prompt as-is, or `(no user response — end of session)` when the window ends at end of file or at the next invocation.

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`, all projects)
- `--this-repo` — scope to this repo's worktree project dirs, in every declared account unless a top-level `--config-dir` names one (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--all-accounts` — read every account `~/.claude/transcript-config-dirs` declares, not the active account's alone. The output is not for publication (see `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file").
- `--branches B1,B2,...` — filter to specific branches. Attribution follows the "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`.
- `--since DATE` — inclusive start date (`YYYY-MM-DD`)
- `--until DATE` — inclusive end date (`YYYY-MM-DD`)
- `--skills SKILL1,SKILL2,...` — comma-separated skill names to match (default: `code-review,plan-review,ready-for-review`)
- `--truncate-chars N` — maximum characters for the review output block (default: 1000)
- `--out PATH` — write output to this file instead of stdout

`--branches` filters on the invocation record's attributed branch, not a session-wide branch — a session whose branch changes between the review invocation and the user's reply is selected by where the invocation itself happened.

**Sample output.**
```
### my-project · abc12345 · 2026-05-20
Skill: code-review  branch=main  (line 42)

--- REVIEW OUTPUT (truncated to 1000 chars) ---
The auth middleware bypasses rate limiting when the `X-Internal` header is
present. Any caller who can set that header gains unrestricted access. The
header check should be restricted to requests originating from the internal
load balancer, validated by IP, not by header value alone.

--- USER RESPONSE ---
Good catch. I'll add IP-range validation before trusting that header.
---
```

**When to reach for it.** Surface sessions where the human pushed back on, accepted, or acted on a review skill's output. Use as a dataset for evaluating review quality — look at what the user said immediately after the AI review to judge whether the finding was acted on, disputed, or ignored. Use `--out` to save output for offline analysis.

---

## review-round-cost

**Purpose.** Per-branch dollar cost of the `plan-review`/`code-review`/`ready-for-review` review loop: opens a round at every invocation of one of the three skills (the `Skill` tool_use path and the `/slash` path, which opens a round only on a fresh user prompt) and at every main-thread `Agent`/`Task` dispatch of a `review-orchestrator` (which runs `code-review` in its own transcript), except a call one of this repository's gates denied (see "A call one of this repository's gates denied opens no round" below). It closes each round at the next round-open or the next fresh user prompt (see `docs/transcript-analysis.md` § "Terms"). It prices every main-thread turn in that window plus every subagent transcript dispatched inside it (recursive `toolUseId` join, following a reviewer spawned from inside another subagent too). Every invocation is its own round -- no dedup by diff-state, since token cost is incurred whether or not the round produced findings. Read-only, corpus-wide, no `gh` calls.

**Flags.**
- `--projects GLOB` / `--this-repo` -- project directory scope (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--branches B1,B2,...` -- filter to specific branches (default: all). A round's branch follows the "Detached-`HEAD` attribution" and "Pre-branch default-branch attribution" blocks in `docs/transcript-analysis-attribution.md`.
- `--since DATE` / `--until DATE` -- inclusive absolute date bounds (`YYYY-MM-DD`) on each round's own opening timestamp, matching `judgment-pair`'s convention. These narrow which *rounds* are counted, not which turns are priced -- a branch's "branch $" denominator in the reconciliation line below is always its full, unwindowed corpus total, so a `--since`-narrowed run compares in-window round dollars against all-time branch spend.
- `--skill NAME` -- an output filter over already-detected rounds to one of `code-review`/`plan-review`/`ready-for-review` (default: all three), applied after detection exactly like `--branches`/`--since`/`--until`. It never narrows round-window detection itself, so a round's own `main $`/`agent $`/`agents` figures are invariant to which `--skill` value is passed -- only which rounds are printed and aggregated changes. `branch_totals` (the reconciliation line's denominator, below) is likewise never narrowed by `--skill`, so a filtered run's lower round-share percentage reflects an unchanged denominator against a smaller numerator, not a regression.
- `--pooled` -- render a pooled cross-account share block instead of the per-branch table and footer, publishable only under `docs/private-project-redaction.md` § "The owner can authorize one figure, case by case". See "Pooled mode" below.
- `--show-withheld` -- requires `--pooled`; also prints the figures the dominance-precision floor would otherwise withhold, plus the two data-quality-gap lines plain `--pooled` never prints, under a `DO NOT PUBLISH` banner on both stdout and stderr. Never publishable -- see "Pooled mode" below.

**Round detection caveats.**
- **A dispatch spawned from inside another subagent prices into its round.** The session's one flat `subagents/` index resolves it.
- **Main-thread only.** A review skill invoked *inside* a dispatched subagent is already priced as that dispatch's own cost; counting it as its own round would double-count its dollars. That subagent's own review-skill spend, if reached from outside any round window, lands in the branch's non-round remainder below -- visible, not silently dropped.
- **A review `/slash` tag opens a round only in a fresh human prompt.** "Fresh user prompt" is defined in `docs/transcript-analysis.md` § "Terms". The check is heuristic, so a tag carried as text inside a fresh prompt can still open a round.
- **A malformed `Skill` block opens no round and does not abort detection.** A `Skill` tool_use whose `input` is not an object, or whose `skill` is not a string, is skipped, as a malformed spawn block is.
- **A main-thread `review-orchestrator` dispatch is a round.** `review-orchestrator` is the only agent type the code recognizes as running a review inside a subagent, and the dispatch itself opens a `code-review` round. Its reviewers and `code-writer` dispatches are priced into that round. Its own `Skill` call is never a second round. The dispatch counts as a round whether or not it invoked a review skill; see `docs/transcript-analysis-reviewers.md` § "author-outcome", "Orchestrator rounds", for the halted and never-ran cases. A dispatch one of this repository's gates denied is not a round; see the next bullet.
- **A call one of this repository's gates denied opens no round.** A `Skill` or `review-orchestrator` spawn call opens no round and ends no window when a non-sidechain record of its session holds a denial for its `tool_use` id.
  - Counts as a denial:
    - A legacy `hook_blocking_error` attachment from any hook, with a non-empty `toolUseID` and a `hookEvent` that is absent or `PreToolUse`.
    - An `is_error` `tool_result` whose text names a gate this repository ships.
  - Still opens a round:
    - An ordinary errored call.
    - A current-shape denial by a hook this repository does not ship.
    - A legacy attachment with no usable id.
    - A call the permission layer, auto mode or the user refused.
  - Residuals:
    - A denied spawn inside an open window counts in that round's `dangling`.
    - An errored `review-orchestrator` result that names a shipped gate loses its round even when the subagent ran, an undercount.
    - `author-outcome`'s orchestrator-spawn scan reads every block of a round-open record without the denial filter, so a record holding a launched round opener and a denied `review-orchestrator` spawn counts the denied one under "orchestrator dispatches with no readable transcript records".
  - Still count a denied call:
    - `routing-guard`, as a round.
    - The invocation counters (`subagent-mix`, `judgment-pair`, `skill-invocation`) count a denied `Skill` call as an invocation.
- **A round's dollars are attributed to its own opening branch across its whole window.** Every dollar inside a round's window -- not only the opening record's own turn -- is attributed to the branch the round opened on, even when the session's own `gitBranch` changes partway through the window (e.g. a worktree switch mid-review). A record outside every window carries forward the last main-thread branch, unaffected by any window.
- **A mid-review user interjection closes the window early.** The window closes at the first fresh user prompt *or* the next round-open, whichever comes first -- a user message sent partway through a review (before the reviewer's own output lands) ends the round there, and everything after it belongs to whatever comes next, not to the interrupted round.
- **A task notification does not close the window.** A round keeps pricing the main thread's response to a background reviewer or CI watch, and any dispatch after it. The window runs to the next human prompt, the next round-open or the end of the session, so it can include unrelated main-thread work, and `main $` is an upper bound on what the review itself cost the main thread.
- **A round open at session end is priced through the last record.** No closing fresh user prompt and no next invocation before EOF still prices every turn and dispatch through the transcript's end -- never dropped or thrown on.
- **A malformed-usage turn is excluded, not priced.** A usage-bearing turn whose usage is not an object, or whose token fields are not non-negative integers, is excluded from the round's dollars, tokens and unpriced counts and from the branch totals, and its spawn blocks are still followed. The exclusion applies inside round windows and inside dispatches alike. Inside a round window it is counted and shown on the `MALFORMED USAGE` footer line below.
- **One malformed-usage shape crashes the command.** A truthy non-object `usage` in a run of records sharing one `requestId` raises `AttributeError` in the dedup step, before the exclusion runs. The dedup-step limit is stated once, in `docs/pr-cost.md` § "The `review_rounds` cell".

**Reconciliation line.** `round $ X of Y branch $ (Z%)`, printed per branch: `X` is that branch's own rounds' summed dollars (main + subagent), `Y` is the branch's full corpus total (main + subagent, round or not). The gap between them is real work the review loop's own windows don't capture -- everything from ordinary implementation turns to a review-skill dispatch reached only from inside a subagent (see above). The "Non-round dollars" footer is the same ratio summed across every branch with at least one round in scope; a branch with zero rounds is not reported at all, so it never enters either sum. The "Subagent-dispatch dollars" footer is the subagent-only component of round dollars (`agent $`, summed across every round in scope), expressed as a share of that same branch-dollars denominator. It counts every Agent/Task dispatch spawned in a round window, nested dispatches included, whatever the agent type. It is narrower than "round $" above, which also includes each round's own main-thread turns. Under more than one scan root the footer prints one `account-<K>`-prefixed block per root, summed only from that root's own branches, never blended across roots. Under a single root it prints one unprefixed block, as shown below. "Dangling dispatches"/"Unpriced turns" sum, across every round, a dispatch with no readable `meta.json`/`.jsonl` pair and a turn on an unrecognized model ID, respectively -- both are counted inside round windows only. What falls outside them is listed under "Coverage the scan-gap refusal does not give" in "Pooled mode" below.

**`MALFORMED USAGE` line.** When any usage-bearing turn inside a round window was excluded as malformed (see "Round detection caveats"), the footer prints one more line after the unpriced-turns line, once per root block under more than one root:

```
MALFORMED USAGE — <n> usage-bearing turns inside round windows had non-numeric or negative token fields and were excluded from this report's dollars
```

It counts inside round windows only, as the unpriced and dangling lines do, and prints nothing when the count is zero. A malformed turn outside every round window is excluded from the branch figures and from the "Non-round dollars" line without being counted, so branch totals omit such turns even when no `MALFORMED USAGE` line prints. `--pooled` prints no such line.

**PR numbers.** This subcommand prints branch names only, never a PR number -- compose with `pr-link --branches B1,B2,...` (against this command's own `--this-repo` output) to map a reported branch to its GitHub PR, rather than embedding a `gh` join here.

**Redaction.** Follows `subagent-mix`'s own contract exactly (see `docs/transcript-analysis-activity.md` § "subagent-mix") for per-branch rows: under more than one scan root, a branch name prints raw only under `--this-repo` (`account-<K>/<branch>`), else opaque (`account-<K>/branch-<N>`), with `DO NOT PUBLISH` on stdout and stderr; under a single root there is nothing to redact, so branch names print raw unconditionally. `subagent-mix` has no cross-branch footer to compare against. This command's own footer is root-partitioned the same way its per-branch rows are, so it never blends two roots' dollars into one recoverable figure. This is a stronger de-anonymization/correlation key than any prior redacted subcommand's aggregate-only output: `subagent-mix`'s own `CR`/`PR`/`RR` columns disclose per-skill *counts* per branch today, but never a dated dollar series the way this table's per-round `date`/`main $`/`agent $` columns do -- the same acknowledgment `redaction.py`'s docstring already makes for an exact-cent dollar column, extended here to a per-branch, per-round, dated one.

**Sample output.**
```
REVIEW ROUND COST SOURCES (this repo (N project dirs: L live, U unlisted); 1 root (no ~/.claude/transcript-config-dirs declared))

account-1/some-feature-branch
  rounds=6  (code-review=3  plan-review=1  ready-for-review=2)
  round $12.40 of $31.75 branch $ (39.1%)
   #  skill              n  date        main $   agent $  agents   total $
   1  plan-review        1  2026-08-02    0.41      1.88       4      2.29
   2  code-review        1  2026-08-03    0.55      2.10       5      2.65

Totals: 4 branches, 19 rounds (code-review=11  plan-review=4  ready-for-review=4)
Mean rounds per branch: 4.75
Mean $ per round — code-review 2.41  plan-review 1.90  ready-for-review 1.12
Non-round dollars: 61.2% of branch dollars fell outside every round window
Subagent-dispatch dollars: 24.7% of branch dollars, inside round windows
Dangling dispatches inside round windows: 2 (no readable meta.json/jsonl pair)
Unpriced turns inside round windows: 0
```

`#` is the branch-wide round ordinal; `n` is that skill's own ordinal within the branch (the sub-breakdown). A skill with zero rounds anywhere in scope prints `no data` for its own "Mean $ per round" entry, never a computed `0.00` or a division-by-zero.

**Pooled mode.** `--pooled` renders a fixed cross-account block of dimensionless shares with bootstrap confidence intervals, in place of every per-branch row and the footer above.

- It never directly prints a dollar amount, a raw count, or a per-account/per-project/per-branch split.
- A small pool can still reveal its round count through the shares (see "Small-pool residual" below).
- Each dollar share is a share of list-price compute, never billed spend, and each "Rounds by skill" line is a share of round count, all over branches with at least one review round in scope.
- A branch with priced spend and no round never enters the pool.
- Rerun with `--show-withheld` to also see the figures the dominance-precision floor withholds and the two data-quality-gap lines.
- `--show-withheld` output is never publishable, even when the figures it shows would not have breached the floor.
- Plain `--pooled` never prints the two gap lines, because a gap-free corpus has an exact 0% share on both and the dominance-precision floor, which does not otherwise weigh them, would withhold every healthy corpus.
- See `docs/private-project-redaction.md` § "The owner can authorize one figure, case by case" for the approval gate a pooled figure must satisfy; nothing in this command checks it.
- When today is past the earliest re-verify-by date in the rate table, or the transcript-usage drift canary has fired, the block prints a `STALE PRICING` or `PRICING INTEGRITY` line above the shares, under `--show-withheld` too.
- The stale-rate line warns that the dollar shares may be wrong and states that the "Rounds by skill" shares do not depend on the rates.
- A dominance breach on a dollar share still blanks every printed share, the "Rounds by skill" shares included.
- The drift line warns that every figure may be wrong.
- Neither line refuses.
- A third conditional line, `OVERRIDDEN ROOTS`, prints after the publication pointer (after the `DO NOT PUBLISH` banner under `--show-withheld`) and above the caption, when `_config_dir.py`'s `declared_roots_file_is_overridden()` is true. It is not a pricing-trust line.
- The overridden-roots line says the corpus came from an overridden roots set rather than this machine's declared accounts, so the block is not publishable. A block that carries it must never be published, as `docs/pr-cost.md` states for the same predicate.
- The overridden-roots line never refuses. A synthetic-corpus run is the safe smoke-test route (see `docs/transcript-analysis.md` § "Testing against a synthetic corpus"), so the override stays runnable.
- The overridden-roots line depends only on the environment, so it adds no data-dependent bit.
- The drift line is the one data-dependent exception to the fixed line set.
- Its trigger is a contiguous multi-record requestId run whose records disagree on an invariant input/cache usage class, merged by `dedup_turns_by_request_id`; a disagreeing non-contiguous group is rejected before the canary and never sets it.
- The comparison leaves out some all-zero `<synthetic>` records.
- Every main transcript and every spawn's dispatched-subagent transcript the scan reads or prices counts, whether or not a round window contains it, so the bit is scan-wide.
- The subagent-format canary has no caller on this command, so its absence says nothing about the subagent layout.
- The stderr withheld notice fires on drift and on any unrecognized line, so it is a superset.
- Any further data-dependent bit needs its own review.

**Withholding floors.** A breach of either floor degrades every printed share to `(95% CI not computed — too few branches in scope)`, not one share, because a single blank would itself reveal which share breached:

- Count floor: fewer than four branches in scope, or fewer than two contributing accounts, withholds the block. The root-count refusal below does not guarantee two accounts actually contributed a branch.
- Dominance-precision floor: for each printed share, the dominant account's weight in that share's denominator is compared with the share's 95% CI. When the CI contains every value that account's own share could take, with the other accounts' combined share anywhere in 0-100%, the figure is functionally a single-account disclosure at the CI's stated precision. An exact 0% or 100% share always trips this floor, at any weight. Its CI collapses to that single point, and so does the set of values the dominant account's own share could take. A corpus with no subagent dispatch inside any round window (0% on "subagent dispatches only") is therefore withheld whole.
  The floor weighs each account's share of the denominator the printed share divides by. It does not weigh how much of the share's own numerator one account supplies. A printed per-skill share can therefore still be drawn mostly from one account, for example when that skill ran in only one account.

**Small-pool residual (not a floor or a refusal).** A branch unit is one branch in one account with at least one review round in scope. The only pool-size floor is four branch units and two accounts, so a block that clears it can still describe a small pool.

- The four-unit floor is sized for bootstrap validity.
- The two-account floor bounds single-account disclosure.
- In a small pool the printed CI endpoints can approximate the spread of per-branch shares.
- The three "Rounds by skill" shares can also reveal the round count itself. A three-way split printed at one decimal stops identifying the total somewhere past roughly 100-200 rounds. Below that, the smallest total consistent with the printed triple is usually the exact count.
- A small-pool claim is a bounded range on a private-corpus count, which `docs/private-project-redaction.md` bars from any artifact.
- The block does not print pool size, so the proposer reads it from a non-pooled `review-round-cost` run over the same scope. That footer is per account: each account with rounds in scope prints its own block, prefixed with an account label and starting "Totals: N branches, M rounds", and an account with no rounds prints none. Pool size is the sum across the printed blocks.
- Treat the pool as small below about 200 rounds (the round-count path) or about 8 branch units (the CI-spread path).
- Both thresholds are rough and not measured on a corpus.
- When in doubt, call the pool small.

`--pooled` refuses each of these, exiting 2 with a message that names the cause:

- `--branches` -- names branches; a branch-scoped figure is a per-deliverable figure
- a non-default `--projects` glob -- a named glob is a per-project dimension
- `--skill` -- narrows the numerator against an un-narrowed denominator and degenerates the per-skill lines
- `--since` / `--until` -- whole period only, never a time series
- the top-level `--config-dir` -- collapses the pool to one named account
- `--this-repo` -- not implemented as a pooled scope (a product decision, not a policy bar)
- exactly one resolved scan root -- a single-account figure is a per-account figure. The refusal names `~/.claude/transcript-config-dirs`
- a resolved scan root, a project directory, or a main-thread transcript that exists but cannot be read -- that part of the corpus would silently drop out of the pool. Checked only after the full scan. The refusal names neither the path nor a count
- an unexpected error interrupts the corpus scan or the pooled render -- a generic abort distinct from the scan-gap refusal above, since the scan-gap accounting didn't anticipate it. The run produced no valid pooled figure. Rerun without `--pooled`: if that run succeeds, the failure was transient or is in the pooled render itself. The message is followed by the exception's class name alone, never its message text, which may embed a path

**Coverage the scan-gap refusal does not give.**

- An unreadable `subagents/` directory, `*.meta.json`, or dispatch transcript counts as a dangling dispatch instead of refusing.
- Inside a round window, that shows in the dangling-dispatch share, which prints only under `--show-withheld`.
- Outside every round window, those dollars drop out of the branch-spend denominator. Dollars of turns on an unpriced model drop out the same way. Both inflate the inside-round share.
- Turns excluded as malformed usage (see "Round detection caveats") are excluded from the pooled shares' dollars, inside a round window and outside every window alike, and have no share of their own.
- A declared account skipped as invalid or unreadable is a stderr-only notice, not a refusal. This fail-open behavior is deliberate: `declared_roots_matching`'s own docstring makes a stale `~/.claude/transcript-config-dirs` line non-fatal, since a config-file problem must never break every invocation. The notice names neither the entry nor a count. A pool missing an account still prints, and the missing account changes the dominance weights.
- Lines that fail UTF-8 or JSON decoding are dropped individually. A transcript with no decodable line reads as empty, and a dispatch transcript with none prices as a resolved $0 dispatch rather than a dangling one. A dropped record can move spend between rounds and branches, so the skew has no fixed direction.
- A dangling symlink at the project-directory or transcript level reads as absent, not as a gap. The same holds under the invoking profile's own `projects/` root, where it also prints no skipped-account notice.
- A `*.jsonl` symlink to another transcript inside a scanned root is read twice. The main-thread dollars and the round count double for that transcript. Its subagent dispatches price as dangling because the alias copy's subagent directory derives from the alias name, so the dangling-dispatch share rises instead.
- Pool membership is the invoking profile's own `projects/` plus the declared roots. The same cited command run from a different profile, or against a different declared-roots file, can resolve a different pool.
- A run whose roots set is overridden (see `docs/transcript-analysis.md` § "Testing against a synthetic corpus") prints the `OVERRIDDEN ROOTS` line and is not publishable. The line does not refuse, and it does not tell the reader which environment variable set the override.
- Under `--pooled`, any stderr diagnostic the command doesn't recognize is withheld behind one fixed notice. Rerun without `--pooled` to read it.

Each share gets a 95% CI from a fixed-seed, 2,000-resample percentile bootstrap resampled over branches, since every statistic is a ratio of two branch-level sums. The digits reproduce only for the same corpus, resolved root paths, and interpreter version, since CPython does not pin `Random.choices`' mapping from the stream to indices. The resampling unit is an account plus a branch name, so same-named branches in different projects of one account merge into one unit. The 95% level is nominal, and actual coverage is lower when few branches are in scope.

**Sample output** (every figure below is illustrative filler, not derived from any real run):
```
REVIEW ROUND COST SOURCES (*; pooled)

POOLED — publishable only under docs/private-project-redaction.md
§ "The owner can authorize one figure, case by case". Propose the figure, this exact
command, and the destination artifact to the owner, then cite the owner's
approval in that artifact. Nothing here checks that for you. Before citing
this alongside any rate or count already published elsewhere (e.g. a $/PR
rate or a branch count), name that composition in the proposal — these
shares were not designed to be composed with a figure outside this block.
Before proposing a plain --pooled figure, run the same command with
--show-withheld first and check the two data-quality gap shares, which
plain --pooled never prints. In the proposal, state without digits
whether either gap share or its upper bound prints above zero and
whether a skipped-account notice appeared on stderr. Keep that
statement out of the artifact and its citation. The proposal must also say,
without digits, whether the pool is small (few branch units or few rounds;
docs/transcript-analysis-review-rounds.md § review-round-cost, Small-pool residual, says
how to judge). Keep the small-pool statement out of the artifact and its
citation as well.

Pooled across the scan roots resolved for this run, whole period. Every
dollar share below is a share of list-price compute, never of billed
spend; the Rounds by skill lines are shares of round count. Every figure
covers only branches with at least one review round. No dollar amount, no
raw count, and no per-account, per-project, or per-branch split is
emitted directly. In a small pool, the Rounds by skill shares can still
reveal the round count, and the interval endpoints can approximate the
per-branch spread.
Each interval is a 2,000-resample percentile bootstrap resampled over
branches, so it reflects branch-to-branch variation, treating the branches
in scope as a sample of ongoing work. The 95% level is nominal. Actual
coverage is lower when few branches are in scope.

[optional: STALE PRICING line, then PRICING INTEGRITY line, each followed by a blank line; printed only when its condition holds]

  Share of branch spend
    inside round windows          40.0% (95% CI 35.0-45.0%)
    outside every round window    60.0% (95% CI 55.0-65.0%)
    subagent dispatches only      22.0% (95% CI 17.0-27.0%)
  Round-window spend by skill
    code-review                   50.0% (95% CI 45.0-55.0%)
    plan-review                   30.0% (95% CI 25.0-35.0%)
    ready-for-review              20.0% (95% CI 15.0-25.0%)
  Rounds by skill
    code-review                   55.0% (95% CI 50.0-60.0%)
    plan-review                   25.0% (95% CI 20.0-30.0%)
    ready-for-review              20.0% (95% CI 15.0-25.0%)
```

A withheld block prints `(95% CI not computed — too few branches in scope)` for every share. A share with a zero-dollar denominator (a branch with a round but no priced spend) prints `(95% CI not computed — no priced branch spend)` for that share alone. Neither wording's own reason clause contains a digit. Under `--show-withheld`, a "Rounds affected by a data-quality gap" section with `dangling dispatch` and `unpriced turn` lines follows the last section above.

**When to reach for it.** Answer "what did the review loop on this branch actually cost, and how many rounds did it take" -- `reviewer-yield` has no dollar column or per-branch axis, `review-trace` numbers and prices nothing, and `pr-cost` records one figure per branch, plus a round-level `review_rounds` cell in rows recorded after that column was added, from which read mode prints three per-skill round counts and no round dollars. `review-round-cost` stays the way to read rounds from live transcripts. Compose with `pr-link --branches` for PR numbers, and with `pr-cost`/`workstream-cost` for the branch's other cost angles.

---

## review-cost-by-size

**Purpose.** How `code-review` round count and round cost vary with recorded-PR size. It reads the `review_rounds` cell of the pr-cost ledger (see `docs/pr-cost.md`), keeps each PR's one current row for this checkout's origin repository, and prints aggregates, ledger diagnostics and one row per PR. It reads no transcript, so a PR's round series survives after its transcripts age out of Claude Code's retention.

**Requires a pr-cost ledger, and no `gh`.** The report makes no `gh` call. It runs one local `origin` remote lookup, then reads the ledger file. Run `pr-cost --record` first (it needs the `pr_cost_recording` config key). When the report reports no PR, it exits 0 with `n/a` aggregates over zero PRs and the diagnostics' counts, and prints one of two `No PR reported.` messages:
- With no ledger, or a ledger holding no row for this repository, the message says so and points at `pr-cost --record` and the `pr_cost_recording` config key.
- When rows exist but none is reported, the message refers to the diagnostics' counts of the PRs left out.

**Exit codes.**
- 2 -- a refused flag scope, an unresolvable config directory, or a non-empty `PR_COST_LEDGER_PATH` while more than one account root resolves.
- 1 -- any other failure before a report prints:
  - The `origin` remote.
  - A relative `PR_COST_LEDGER_PATH`.
  - A ledger file that cannot be read or is not text.
  - A bad row in a ledger that is read. The message names the account (`account-N`) and the parser's rule, never a path, value or cell. The recovery for an unparsable `review_rounds` cell is under `docs/pr-cost.md` § "Data".
  - A header failure in a ledger that is read: a zero-length file, an unrecognized first line, or a ledger written by a newer checkout. The message is the parser's text, and this command appends no pointer to it. Only the newer-checkout message carries a recovery hint of its own: update this checkout.

**Flags.**
- `--this-repo` -- required. It selects the ledger rows recorded for this checkout's origin repository, and the command exits 2 without it and refuses any `--projects` scope.
- `--all-accounts` -- read every declared account's pr-cost ledger instead of the active account's alone. A PR with more than one row that carries a `review_rounds` cell is excluded and counted, not summed. A private view that prints the DO NOT PUBLISH banner and no publication pointer; see "Publication" below.

Both modes refuse a top-level `--config-dir` (exit 2). The command has no `--config-dir` flag of its own.

**Which rows it reads.**
- Each account's ledger lives beside its `projects` directory, at the `pr-cost` default path. A non-empty `PR_COST_LEDGER_PATH` replaces every account's path with that one file, so the command honors it at one root and exits 2 across several.
- Only a row whose `host` and `repo` equal this checkout's `origin` remote is read. A row superseded by a later capture of the same PR on the same machine is ignored, so a newer degraded row over an older `ok` row is the row read.
- A row with an empty `review_rounds` cell is set aside before any other check. It counts only when no other row of that PR carries a cell.
- A degraded `status` excludes nothing. It marks an older row whose commit, review and file columns could not be fetched, and neither a row's size nor its rounds are among them.
- A round flagged `after_merge` is removed and counted, because its window opened at or after the PR's merge. A round with no `after_merge` flag stays, because the writer omits the flag only when it cannot place the round against the merge.
- A PR is excluded and counted under the first reason it meets:
  - No row of the PR carries a `review_rounds` cell.
  - More than one row of the PR carries a cell, whether from another machine identity, another account, or a regenerated machine identity. No field tells those apart, and summing them could double the rounds.
  - `join_confidence` is `low`. `medium` is kept. A low-confidence row holds the rounds of every PR that used the branch name. `docs/pr-cost.md` § "Join confidence" defines the grade.
  - The cell's `rule` is not comparable with the current review-round rule (`COMPARABLE_ROUND_RULES` in `transcript_analysis/review_rounds.py`). A row a newer checkout recorded under a higher `rule` is excluded.
  - A round that is not after-merge, in any skill's list, holds token splits this checkout's rate table cannot price, such as a model it does not list. The report prints a count only, so it does not name the model.
- The excluded PRs are counts only. No excluded row's branch, machine, host or repository prints.

**What a record measures.** A PR's size is the row's `additions + deletions`. Each round's dollars are its stored main-thread and subagent token splits, re-priced at this checkout's rate table, not the micro-dollars the capture stored. Rows captured under different rate tables compare for the turns the capture priced. A turn the capture could not price is absent from the splits, so it stays missing from the dollars, and the unpriced-turns diagnostic below counts it. A record yields three values: rounds per PR, total dollars per PR, and mean dollars per round (total over rounds). Only `code-review` rounds feed them.

**Aggregates.** An aggregate that cannot be computed prints `n/a`.
- Spearman rho of lines against each of the three values, with tied values taking the mean of their ranks. Each prints as `rho (n=N)`, or `n/a (n=N)` when rho is undefined. Every PR is ranked, so N is the number of PRs reported, which can exceed an elasticity's count.
- Log-log elasticity of each value against lines: the slope of the natural log of the value on the natural log of lines, over PRs with lines above 0 and that value above 0. Each value prints its own PR count, because a zero-dollar PR drops out of the two dollar values only. A value that is the same for every PR counted for it gives slope 0.0 when those PRs' sizes differ.
- Size-bucket medians. Buckets are half-open on lines: 0-149, 150-399, 400-799 and 800 or more. Each prints its PR count and the median of the three values.
- Within-PR trend, over PRs with at least 4 `code-review` rounds: Spearman's rho of round index against round dollars. The line prints how many PRs yielded a rho, their median rho, and the share above zero. A PR whose rounds all cost the same has no rho and is skipped.

**Diagnostics.** Counts only, never a branch name.
- PRs with a current row for this repository, and PRs reported. The two differ by the exclusions and by the PRs with no `code-review` round before merge.
- PRs reported under an older comparable review-round rule, which "Known limits" describes.
- One `PRs excluded, <reason>` line per exclusion above, zeros included.
- PRs with no `code-review` round before merge: a kept PR whose `code-review` list is absent, empty, or held only after-merge rounds.
- Code-review rounds removed as opened at or after merge, counted over the PRs that clear every exclusion above, including those with no `code-review` round before merge. Other skills' after-merge rounds are removed too and are not counted here.
- Unpriced turns and dangling dispatches inside the reported rounds are spend missing from the dollar figures, so nonzero counts mean those figures read low. The **Reconciliation line.** paragraph under `review-round-cost` defines both. Only the reported PRs' `code-review` rounds before merge add to them.
- A `MALFORMED USAGE` line prints after the dangling-dispatches line, only when nonzero: `MALFORMED USAGE — <n> usage-bearing turns inside reported rounds had non-numeric or negative token fields and were excluded from this report's dollars`. Those turns are missing from the dollar figures too. The **Round detection caveats.** list under `review-round-cost` defines the exclusion.

**Header.** `REVIEW COST BY SIZE SOURCES (pr-cost ledger rows for this checkout's origin; <scope>)`, where `<scope>` is:
- `active account only` by default.
- `every declared account` under `--all-accounts`.
- `PR_COST_LEDGER_PATH file, account scope unverified` under a non-empty `PR_COST_LEDGER_PATH`, in both modes. Every account that ran `pr-cost --record` under the variable wrote that one file, so the file is not verified to hold one account. The label prints no path and no value of the variable.

A scope-unverified notice follows the header on every run. In default mode a one-line publication pointer follows the notice. `--all-accounts` prints the private-view banner and no pointer.

**Known limits.**
- A PR's size is its final merged size, not the size each round read, so an early round's dollars are set against changes made after it ran.
- A PR enters the aggregates only with at least one `code-review` round before merge, so rounds per PR floors at 1. `PRs with no code-review round before merge` counts the PRs left out.
- Bucket medians resolve only at the bucket edges above, so a threshold inside a bucket reads from the per-PR rows.
- A round's dollars are `review-round-cost`'s window dollars, an upper bound on review cost (see "Round detection caveats" under `review-round-cost`): fix and other main-thread work inside the window, and every subagent dispatch in it, are priced in.
- Treat the dollars as stale once today is past the earliest `_MODEL_RATE_EXPIRES` re-verify-by date in `transcript_analysis/pricing.py`. They come from the rate table as it stands at read time, and unlike `cost` the command prints no `STALE PRICING` banner.
- Only recorded PRs appear, and a PR is recorded only after its merge, the as-of window and a `pr-cost --record` run. A PR with no row is absent.
- A rule-2 row can lack rounds opened on `HEAD` that the current rule credits to the branch (see `docs/transcript-analysis-attribution.md` § "Detached-`HEAD` attribution"). Its rounds per PR and total dollars per PR can read low, and its mean dollars per round can move either way. A missing earlier round also shifts the positions of later rounds in the within-PR trend.
- A row an earlier checkout wrote from a merged-PR list cut at 1,000 PRs is not repaired (see `docs/pr-cost.md` § "Upgrading an existing ledger"). Where a PR past the cut shared the row's head branch name, the row can carry that PR's rounds.
- A row captured after some of its sessions aged out of Claude Code's retention undercounts its rounds, unless the archive held the session and the capturing pass's scope read it (see `docs/transcript-analysis.md` § "Archived transcripts"). The row's `earliest_surviving_activity_at` bears on this and the report does not read it (see `docs/pr-cost.md` § "Capture scope, rounds absence and earliest activity"). A row captured by a checkout whose scope did not read the archive keeps its undercount until a `--record --force --pr N` re-capture replaces it (see `docs/pr-cost.md` § "The `review_rounds` cell"). A row recorded before the `review_rounds` column existed is excluded.
- A `repo` row reads removed worktrees' sessions, and a row with an empty `capture_scope` that a `--this-repo` run recorded does not, so the two are not comparable on `review_rounds`. The report pools both. See `docs/pr-cost.md` § "Comparing rows recorded with `--this-repo`".
- The report does not filter on `capture_scope`. The capture joins a round to a PR by head-branch name alone, so a PR's rounds can include another repository's session on a same-named branch. That holds for a `glob` row and for a row recorded before `capture_scope` existed, whose review-round pass read every project directory unless its run passed `--this-repo` or `--projects`, and it can hold for a `repo` row (see `docs/pr-cost.md` § "Capture scope, rounds absence and earliest activity").
- A row recorded before the writer's join guard can hold a fork PR whose head name equals a local branch name, which inherits that branch's rounds, paired with the PR's size. The writer records nothing for a cross-repository PR (see `docs/pr-cost.md` § "`--record`'s capture"). A same-repository PR whose head name a merged fork PR also used records as `low`, which the report excludes (`docs/pr-cost.md` § "Join confidence").
- A row's size is `additions + deletions` as the ledger holds it. A row with a negative sum is ranked and counted but falls in no size bucket. The writer stores `gh`'s counts without a range check.
- A row recorded before the writer's join guard can be for a PR whose head branch is `main`, `master`, `develop`, a detached `HEAD` or a `worktree-agent-*` name, and such a row carries every round the capture saw on that name, including other repositories' sessions. The writer records nothing for such a PR (see `docs/pr-cost.md` § "`--record`'s capture"). A row holds only an opaque per-run branch label, so the report cannot refuse one of the earlier rows.
- Each account's ledger lives in its own config directory, which has these consequences:
  - A PR worked on two machines shows only the rounds this machine captured, an undercount no field marks.
  - If two machines with distinct machine identities write one ledger file, such a PR is excluded for carrying more than one cell-bearing row.
  - A synced config directory shares one machine identity, so the report collapses to the latest capture with no exclusion count. See `docs/pr-cost.md` § "Residual replication paths the git-tree check doesn't close".
  - Whether any setup shares a file under distinct identities is unverified.

**Publication.** The report is not a publication instrument. It applies no filter on the capture scope a row records and refuses no wider project-directory scope for the reads behind its rows. See `docs/pr-cost.md` § "Capture scope, rounds absence and earliest activity" for what a `repo` row can still hold. A figure from the report publishes only under `docs/private-project-redaction.md` § "The owner can authorize one figure, case by case".
- Default mode prints a one-line pointer to that route under the scope-unverified notice.
- `docs/private-project-redaction.md` § "This repository, one account" states what a proposal for a default-mode figure must quote and state.
- `--all-accounts` is a private view. It prints a DO NOT PUBLISH line on stdout and stderr and no pointer, and its output is never proposed for publication.

**Sample output** (every figure below is illustrative filler, not derived from any real run; default mode, stdout only):
```
REVIEW COST BY SIZE SOURCES (pr-cost ledger rows for this checkout's origin; active account only)
Scope unverified -- this report selects pr-cost ledger rows by this checkout's origin repository and does not filter on the capture scope a row records. A PR's rounds can include another repository's session on a same-named branch; see docs/transcript-analysis-review-rounds.md § "review-cost-by-size".
LEDGER VIEW -- publishable only under docs/private-project-redaction.md § "The owner can authorize one figure, case by case". Quote the scope-unverified notice above in the proposal.

Aggregates -- code-review rounds per merged PR; size is additions + deletions
Spearman rho of lines against (rho; PRs used):
  rounds per PR: 0.94 (n=6)
  total dollars per PR: 0.94 (n=6)
  mean dollars per round: 0.94 (n=6)
Log-log elasticity against lines (slope; PRs used):
  rounds per PR: 0.34 (n=6)
  total dollars per PR: 0.85 (n=6)
  mean dollars per round: 0.51 (n=6)
Size buckets, median per PR:
  0-149 lines: n=2; rounds per PR 1.5; total dollars per PR $0.75; mean dollars per round $0.48
  150-399 lines: n=1; rounds per PR 3.0; total dollars per PR $2.80; mean dollars per round $0.93
  400-799 lines: n=1; rounds per PR 4.0; total dollars per PR $6.10; mean dollars per round $1.52
  800+ lines: n=2; rounds per PR 5.5; total dollars per PR $18.80; mean dollars per round $3.41
Within-PR trend, rho of round index against round dollars, PRs with at least 4 rounds:
  PRs with a rho: 3; median rho 0.90; share above zero 100.0%

Ledger diagnostics
  PRs with a current row for this repository: 14
  PRs reported: 6
  PRs reported under an older comparable review-round rule: 2
  PRs excluded, no review_rounds cell recorded: 5
  PRs excluded, more than one row with a review_rounds cell: 0
  PRs excluded, join confidence low: 1
  PRs excluded, review-round rule not comparable with the current one: 0
  PRs excluded, a round this checkout cannot price: 0
  PRs with no code-review round before merge: 2
  Code-review rounds removed as opened at or after merge: 3
  Unpriced turns inside reported rounds: 2
  Dangling dispatches inside reported rounds: 0

Per-PR rows, sorted by lines then PR number
       PR     lines  rounds     total $      mean $
     9101        42       2       $1.10       $0.55
     9102        87       1       $0.40       $0.40
     9104       260       3       $2.80       $0.93
     9107       610       4       $6.10       $1.52
     9110     1,480       5      $16.60       $3.32
     9113     3,720       6      $21.00       $3.50
```

**When to reach for it.** Answer "does the spend in code-review rounds grow with a PR, and by how much", for example to ground a diff-size threshold on a measurement of round spend, over the PRs captured since the `review_rounds` column. Reach for `review-round-cost` instead for one branch's round-by-round cost, and for `pr-cost` for a PR's whole-branch cost.
