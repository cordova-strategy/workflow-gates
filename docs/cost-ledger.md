# Cost-trend ledger

A local, per-account, append-only record of this repo's own
volume-invariant workflow cost and efficiency metrics — one row per week per
machine, appended by `transcript-analysis.py cost-ledger --record`. Claude
Code deletes transcripts on a rolling window (`cleanupPeriodDays`, default
30 days), so a week not recorded while it is still observable cannot be
recovered later; the ledger survives past that deletion, but — unlike a
git-tracked file — has no built-in backup or cross-machine replication of
its own. See `.claude/plans/cost-trend-ledger.md` for the full design
rationale, including the error-path contracts the recorder implements and
why several candidate columns (a corpus fingerprint, a per-turn denial
denominator) were left out.

`--record` requires the `cost_ledger_recording` config key to resolve true
(prompted by `install.sh`, alongside `pr_cost_recording`; see
[`docs/config-file.md`](config-file.md) for the file and legacy-fallback
mechanics).

## Schema

| Column | Source | Why it is in the ledger |
|---|---|---|
| `week` | ISO week label | Join key |
| `machine` | generated identity (see "Data" below) | Distinguishes rows from different machines when an operator compares ledger files by hand across them |
| `rates` | `_PRICING_FETCH_DATE` | Rows computed under different price tables are not comparable; adding a model's row changes a week's dollars within one `rates` stamp, from the first row recorded after the model was priced |
| `usd` | `cost-trend` | Volume, not efficiency — present for context, not for scoring |
| `context_pct` | `cost.compute_cost_trend_data` (`context_class_dollars`) | Context-class (cache read + both cache-write tiers) dollar share of the week's spend — the ~88%-of-the-bill thesis |
| `opus_pct` | `cost-trend` | Model-routing discipline |
| `ge200k_pct` | `cost-trend` (`context_over`) | Dollar share of turns whose context crossed the >=200k bucket — cost-trend's own existing "Context%" column, a distinct metric from `context_pct` |
| `denials` | `review-trace --deny-summary` | Gate friction, raw count |
| `reviewer_gap_pp` | `reviewer-yield` | Percentage-point gap between the findings-found and zero-finding cited-path edit rates |
| `note` | operator-supplied `--note` | What changed in the workflow that week -- must be printable ASCII (no em dashes, curly quotes, or accented characters) and must not contain markdown link/image syntax |

`denials`'s scan scope widened on 2026-09-06 to include subagent (sidechain)
transcript records alongside the main thread, matching `review-trace`'s own
widened default scope. A row recorded before that date and one recorded
after it are not comparable on this column alone.

Every column that reads `--this-repo` scope (`usd`, `context_pct`, `opus_pct`,
`ge200k_pct`, `denials`, and `reviewer_gap_pp`) widened when `--this-repo` began
reading the project directories of removed worktrees under
`<main>/.claude/worktrees/`. A row recorded with `--this-repo` before that
change and one recorded after it are not comparable. The default `--record`
scope is machine-wide and did not change. Each machine takes the change at its
own `git pull`, and the ledger has no scope column that marks which rows
predate it.

`reviewer_gap_pp` holds the reviewers that a main-thread `review-orchestrator`
dispatch ran when the checkout that recorded the row counts them, in any week
with such a dispatch. The `review_orchestrator_routing` config key makes those
rounds routine on an account that turns it on, and an explicit request can
start one on any account. One row can mix accounts, so it can mix both paths.
For an account with the key on, a row recorded by a checkout that does not
count them left out every reviewer its orchestrator-routed `/code-review`
rounds ran. A row recorded by a checkout that counts them and one recorded by
a checkout that does not are not comparable on this column alone, whatever
their dates. Both kinds measure `Active` and `Edited` from each dispatch's
paired result, so the threshold does not differ between them. Recorded rows
are never recomputed and transcripts expire, so the series cannot be
backfilled across that boundary. A row carries no marker of which kind
recorded it.

When `--record` prints a stderr line that follows its `cost-ledger: ` prefix with
`(Rates pool` (the share line) or `(review-orchestrator dispatches` (the coverage
line), carry the counts into `--note` only for a week where one of these holds:
- The row's population differs from the previous row's: the first row an
  upgraded checkout records, a `review_orchestrator_routing` flip, or a change
  of declared accounts.
- The coverage line shows a non-zero count other than `read`.

Noting takes a second `--record --force --note "..."` run, which repeats the
whole-corpus scan. `docs/transcript-analysis.md` § "reviewer-yield" describes
both lines.
- A share line, or a coverage line whose only non-zero count is `read`,
  describes the row's population, not a gap.
- Note the counts as counts, not as a gap. A non-zero `had no readable
  transcript` count can mean a missed orchestrator transcript, and a non-zero
  `had no sidecar` count a missed nested-reviewer sidecar. Either can instead
  come from a dispatch that never ran, and the line alone does not tell which.
  The bullets under the coverage line in
  `docs/transcript-analysis.md` § "reviewer-yield" give the causes.

A `review_orchestrator_routing` flip moves dispatches between the inline and
orchestrator paths without changing whether they count, so its note records the
share and coverage, not a dispatch-count change. These lines
are local counts for the operator's `--note`, not figures for a PR, an issue or
any other public artifact.

To set the note, or to re-record after a transient read failure, run
`--record --force --note "..."` before the current ISO week (UTC) ends. A
non-zero `had no readable transcript` or `had no sidecar` count can come from a
transient read failure. A failure that persists can only be noted.

`context_pct` does not separate a warm cache read from an idle-gap TTL-expiry
rebuild write — both land in the same context-class dollar share; see
`cache-rebuild` for the write-specific breakdown.

`denials` and `reviewer_gap_pp` are scoped to the same Monday 00:00:00 UTC
through the following Monday 00:00:00 UTC (exclusive) ISO-week window as the
other computed columns, not the corpus lifetime. `reviewer_gap_pp` is left
empty when either the findings-found or zero-finding side has zero measured
(Active) dispatches that week — an unmeasured comparison, not a 0pp gap.
When either side's Active count is nonzero but below
`_REVIEWER_YIELD_ACTIVE_FLOOR` (10), the cell reads `insufficient` instead
of a number — the gap is too noisy at that sample size to report as a
percentage-point figure.

`denials` is a raw count and therefore volume-sensitive in the same way
`usd` is; read it alongside the percentage columns, not as a standalone
score.

## Data

Ledger data lives outside this repo, at `$CLAUDE_CONFIG_DIR/cost-ledger.md`
by default (`~/.claude/cost-ledger.md` when `CLAUDE_CONFIG_DIR` is unset) —
a local, per-account file that `--record` creates on first use and never
enters this repo's git tree. Set `COST_LEDGER_PATH` to an absolute path to
record somewhere else instead (a private repo, a synced location) — export
it from a persistent shell init file, not an ad hoc session variable, since
an unset override on a later invocation silently falls back to the default
path instead of erroring.

The `machine` cell is a generated identity, persisted once per config
directory at `<config-dir>/machine-id`:

- Created on first use.
- Permissions `0600`.
- Deliberately never resolved through `COST_LEDGER_PATH`.

Deleting the file mints a new identity, under which existing rows read as
a different machine. See `docs/pr-cost.md`'s "Machine identity" section
for the full contract — `pr-cost` shares the same one.

`--record` unions multiple accounts (declared via
`~/.claude/transcript-config-dirs`) into a single row as usual, unless doing
so would write that union into a ledger path git could commit — then it
refuses (exit 2). The default path isn't one, so this refusal is dormant by
default; it can't detect a cloud-sync folder or bare-repo dotfile manager
(e.g. yadm) also syncing that path, so avoid pointing `COST_LEDGER_PATH` at
either when the union must stay private.
