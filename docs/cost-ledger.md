# Cost-trend ledger

A local, per-account record of volume-invariant workflow cost and efficiency
metrics — one row per closed week per machine, written by
`transcript-analysis.py cost-ledger --record`. Claude Code deletes transcripts
on a rolling window (`cleanupPeriodDays`, default 30 days), so a week not
recorded while it is still observable cannot be recovered later; the ledger
survives past that deletion, but — unlike a git-tracked file — has no built-in
backup or cross-machine replication of its own. See
`.claude/plans/cost-trend-ledger.md` for why each column exists and why several
candidate columns (a corpus fingerprint, a per-turn denial denominator) were
left out.

`--record` requires the `cost_ledger_recording` config key to resolve true
(prompted by `install.sh`, alongside `pr_cost_recording`; see
[`docs/config-file.md`](config-file.md)).

The projects `--record` reads follow `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`".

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
| `note` | typed into the file by a person | What changed in the workflow that week -- must be printable ASCII (no em dashes, curly quotes, or accented characters) and must not contain `\|` or markdown link/image syntax |

`--record` leaves `note` empty on a new row. A note that breaks the rule above
makes the whole ledger unreadable until it is corrected.

`denials`'s scan scope widened on 2026-09-06 to include subagent (sidechain)
transcript records alongside the main thread, matching `review-trace`'s own
widened default scope. A row recorded before that date and one recorded
after it are not comparable on this column alone.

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
paired result, so the threshold does not differ between them. The series cannot
be backfilled across that boundary once transcripts expire. A row carries no
marker of which kind recorded it.

`context_pct` does not separate a warm cache read from an idle-gap TTL-expiry
rebuild write — both land in the same context-class dollar share; see
`cache-rebuild` for the write-specific breakdown.

`denials` and `reviewer_gap_pp` are scoped to the same Monday 00:00:00 UTC
through the following Monday 00:00:00 UTC (exclusive) ISO-week window as the
other computed columns, not the corpus lifetime. `reviewer_gap_pp` reads the
sessions active in that week without their records from after its end. It is
left empty when either the findings-found or zero-finding side has zero
measured (Active) dispatches that week — an unmeasured comparison, not a 0pp
gap. When either side's Active
count is nonzero but below `_REVIEWER_YIELD_ACTIVE_FLOOR` (10), the cell reads
`insufficient` instead of a number — the gap is too noisy at that sample size
to report as a percentage-point figure.

`denials` is a raw count and therefore volume-sensitive in the same way
`usd` is; read it alongside the percentage columns, not as a standalone
score.

## What a run records

One `--record` run considers each week that is all of these:

- closed: the current ISO week (UTC) is never written;
- without a row for this machine;
- inside the window: its Monday is fewer than W days before today (UTC).

W is the smaller of 30 and the lowest `cleanupPeriodDays` among the scanned
accounts. The run reads that setting from each account's own `settings.json`,
and a missing file or key counts as 30. At 30, the window holds four closed
weeks on a Monday or Tuesday and three on other days, so a week stays
recordable for about three weeks after it closes. When every closed week in
the window has a row, the run reads no transcript and succeeds.

W is never above 30, because raising the setting does not bring back deleted
transcripts. A setting below 14 stops the run before any scan, since on some
days no closed week is then still whole. One such account blocks a ledger that
covers several. An unusable `settings.json` also stops the run. `account-N`
numbers the scanned `projects/` directories in the order of their resolved
paths.

## What keeps a week from getting a row

A transcript, project directory or account `projects/` directory that cannot be
read has no known week, so a run without `--force` writes nothing. "What a run
does not catch" lists the exceptions.

These keep back only their own week, and the other weeks are written:

- tokens on a model with no price (the message names the model IDs). A line
  that names model IDs is not for a PR, an issue or any other public artifact;
- turns with malformed usage;
- a reviewer transcript that exists and cannot be read;
- a subagent sidecar (`*.meta.json`) that cannot be used. It has no date, so it
  keeps back every week to record in which its session was active.

A week held back for tokens or usage is not checked for reviewer files, so a
later run can name a second cause.

A week with no priced turns and nothing missing is a quiet week: it gets no row
and is not an error. A reviewer transcript that is not there keeps nothing
back, because nothing can repair it.

## Exit status

The run exits 0 when every week to record was written or is quiet and no week
was lost. It exits 1 in these cases:

- A week was held back, or lost.
- Nothing was written because of the `cleanupPeriodDays` setting or unread
  input, because the scope holds no turns, or because the newest activity is in
  a week later than this machine's clock says it is.
- `--record` is not opted in, the ledger is malformed, the machine identity
  cannot be used, or another run holds the lock.

It exits 2 when several accounts would be written into a git-tracked path (see
"Data"), or when `--projects` spans directory levels. A transcript archive the
run cannot use has its own statuses
(`docs/transcript-analysis.md` § "Archived transcripts").

A **lost** week is not quiet, has no row, is too old to record, and is newer
than this machine's newest row was before the run. The rule has three limits, so
neither exit 0 nor a failure that stops proves that no week was lost:

- A week whose transcripts are all deleted looks quiet, and is not reported.
- A week held back until it is too old is not reported once a later week has a
  row, or while this machine has no row.
- A lost week fails every run without `--force` that still reads its turns,
  until a later week gets a row.

## Fixing what holds a week back

Run these from a terminal outside any agent session: their output can name a
private project.

**An unread transcript or directory.** For each scanned account, list what your
user cannot read, then restore access or move the entry out of `projects/`.
After a move, the next run records those weeks without that data, with no mark
on the rows.

```bash
find -L <config-dir>/projects \( ! -exec test -r {} \; -o -type d ! -exec test -x {} \; \) -print
```

The same command lists an unreadable reviewer transcript. For archived copies,
see `docs/transcript-analysis.md` § "Archived transcripts".

**A sidecar that cannot be used.** This lists them, live and archived. Leave
out the second path where there is no archive:

```bash
find -L <config-dir>/projects ~/.local/state/agent-branch-records/*/projects \
  -path '*/subagents/*' -name '*.meta.json' -exec sh -c '
for f; do
  iconv -f UTF-8 -t UTF-8 "$f" >/dev/null 2>&1 &&
    jq -es "length == 1 and (.[0] | (.toolUseId | type == \"string\" and . != \"\") and (.model | . == null or type == \"string\"))" "$f" >/dev/null 2>&1 ||
    printf "%s\n" "$f"
done' sh {} +
```

A damaged sidecar can instead stop the run with an error, `--force` included.
Replace its content with `{}`.

**A model with no price.** It needs its base input rate in
`_MODEL_BASE_INPUT_RATES`
(`claude/.claude/scripts/transcript_analysis/pricing.py`), from an update of
this repo or added by hand. Add one by hand only for a vendor-published model
ID.

**A cause that cannot be fixed**, such as malformed usage, a turn that names no
model, or a sidecar that cannot be used: record the week with `--force WEEK`.
That works only when the week also has a priced turn. Without one, the week
cannot be recorded.

**A clock-skew refusal.** Correct this machine's clock. If the clock is right, a
transcript holds a turn dated ahead. Find it with this command, for each scanned
account and each day of the week that the message dates the activity to. Leave
out the second path where there is no archive:

```bash
grep -rl '"timestamp":"<YYYY-MM-DD>' <config-dir>/projects ~/.local/state/agent-branch-records/*/projects
```

Move that file out of `projects/`, after which its other turns leave the figures
too.

## Re-recording a week

`--record --force WEEK`, with `WEEK` written as `2026-W23`, computes that one
week and replaces this machine's row for it, or adds one. It records no other
week.

- It writes the row even when something is missing, prints what, and exits 0.
- It prints the old row's line before replacing it, so that a smaller redo can
  be undone by hand. The old row's note is kept.
- It refuses, with exit 1 and no change, a week that is open, outside the
  window, malformed, or without priced turns.

Use `--force WEEK`, one week per run, to redo a row recorded while its week was
still open, as long as that week is inside the window. Such a row can hold only
part of the week. Nothing in the row shows this, and the row blocks the
whole-week row.

## What a run does not catch

A row can be written short, or a week be missed, without failing the run in
these cases:

- A declared account whose directory fails its check is skipped, with only a
  `declared root <N> unreadable` warning. An unreadable declared-roots file
  yields no declared account, and only the resolved-scope line shows it.
- An account whose `projects/` resolves to one already listed is dropped, so its
  `cleanupPeriodDays` is never read. A lower value there can delete a week early
  (inferred, not reproduced).
- A damaged line inside a readable transcript is skipped.
- So is an unreadable subagent transcript that the reviewer figures do not
  score, and a `subagents/` directory that cannot be listed. A reviewer's
  transcript is scored only for the week of its dispatch. An unreadable one
  that runs into the next week can leave that week short, and no message names
  that week.
- With several accounts, the active account's live transcripts are left out
  when its `projects/` is missing or a broken link, and under `--this-repo` also
  when that directory cannot be checked. Nothing is printed unless the
  declared-roots file also lists that account.
- A clock set ahead can write the current week as a closed one.
- A turn with no usable timestamp belongs to no week.
- A shorter `cleanupPeriodDays` at another settings level (managed, project,
  local or `--settings`) can delete a week early (inferred, not reproduced). The
  week then looks like an ordinary low week. Remove or raise the shorter value.
- After `cleanupPeriodDays` is raised, a week that closed before the raise can
  be recorded short, one reported lost included. `--force`, or deleting the
  row, only writes it short again.
- A change to the harness's transcript layout can leave subagent spend out of
  the rows, with at most a warning.

## Reviewer share and coverage lines

For each week it scans, `--record` can print to stderr the lines that
`docs/transcript-analysis-reviewers.md` § "reviewer-yield" describes: the share
line (`(Rates pool`) and the coverage line (`(review-orchestrator dispatches`).
They hold no week back. They are local counts for the operator, not figures for
a PR, an issue or any other public artifact.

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

A week has one row per machine, so a row from a run narrowed by `--this-repo`,
`--projects` or `--config-dir` blocks the full row for that week. No row marks a
change in the declared accounts or in reviewer routing since the previous row.

`--record` unions multiple accounts (declared via
`~/.claude/transcript-config-dirs`) into a single row as usual, unless doing
so would write that union into a ledger path git could commit — then it
refuses (exit 2). The default path isn't one, so this refusal is dormant by
default; it can't detect a cloud-sync folder or bare-repo dotfile manager
(e.g. yadm) also syncing that path, so avoid pointing `COST_LEDGER_PATH` at
either when the union must stay private.
