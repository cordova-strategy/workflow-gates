# Per-PR cost ledger

A local, append-only record of per-PR AI-tooling dollar cost, joined against GitHub PR size — one row per captured merged PR per machine, appended by `transcript-analysis.py pr-cost --record`. Capture before the transcript retention window (`cleanupPeriodDays`, default 30d) expires — once a branch's transcripts age out, the spend in a session the branch-records archive does not hold is unrecoverable (`docs/transcript-analysis.md` § "Archived transcripts"), and the ledger itself has no backup or cross-machine replication of its own.

Unlike the weekly `cost-ledger` (`docs/cost-ledger.md`), whose rows are aggregate-only, every row here identifies one PR — see "Data" and "Redaction: `head_branch` is opaque, `host`/`repo` are raw at rest" below before pointing this tool at any repo other than `claude-config`. Read mode and `--record` also send branch names to GitHub: see "Which branch names reach GitHub" under "`--record`'s capture".

## Schema

Columns, in ledger order (`_PR_COST_LEDGER_COLUMNS` in `claude/.claude/scripts/transcript_analysis/pr_cost_ledger.py`):

| Column | What it holds |
|---|---|
| `host`, `repo`, `pr_number`, `machine` | The row's key. `host` and `repo` are case-folded (`host` alone for a bare hostname, `repo` as `owner/name`), stored raw (never scrubbed at rest — see "Redaction: `head_branch` is opaque, `host`/`repo` are raw at rest") since both must stay stable and comparable across runs; PR numbers are unique only per-(`host`, `repo`), so both are part of the key from the first row — a same-named `owner/repo` on two different hosts (e.g. a GHE instance and github.com) is two distinct keys, not one. |
| `head_branch` | The joined branch, stored in its already-scrubbed form. |
| `merged_at` | The PR's `mergedAt` from `gh`. |
| `rate_stamp` | The pricing table's fetch date (`_PRICING_FETCH_DATE`) in effect when the row was computed — rows under different rate stamps are not directly comparable; see "Comparing rows across rate stamps" below. |
| `captured_at` | When this row was written. |
| `join_confidence` | `high` / `medium` / `low` — see "Join confidence" below. |
| `supersedes` | Empty, or the `captured_at` of the prior row this one corrects. |
| `status` | `ok` / `degraded_rate_limit` / `degraded_network` — see "Row status" below. |
| `cache_read_usd`, `cache_write_5m_usd`, `cache_write_1h_usd`, `output_usd`, `input_usd` | Dollars by token class. |
| `cache_read_tokens`, `cache_write_5m_tokens`, `cache_write_1h_tokens`, `output_tokens`, `input_tokens` | Token counts by class — the retained figures behind the token-total comparison in "Comparing rows across rate stamps". |
| `unpriced_turns`, `unpriced_tokens` | Turns whose model ID wasn't recognized by the price table, and their token count. An unrecognized model is excluded from pricing, not priced at $0 — a nonzero value here means the dollar columns understate this row's true cost. |
| `turn_count`, `session_count` | Priced-turn count and distinct session count attributed to this branch. Attribution follows the "Subagent attribution", "Pre-branch default-branch attribution" and "Detached-`HEAD` attribution" blocks in [`docs/transcript-analysis.md`](transcript-analysis.md); see "Pre-branch and subagent attribution" below for how that moves a row's figures. |
| `opus_dollars`, `opus_dollar_share_pct` | Opus-family spend, in dollars and as a share of this row's total. |
| `sum_context_at_turn`, `mean_context_at_turn` | The additive sum and its derived mean — kept alongside each other so a cross-PR rollup can be computed as a true average, not an average of per-row averages. |
| `additions`, `deletions`, `changed_files` | From the PR lookup's size fields (see "`--record`'s capture"). |
| `commit_count`, `review_comment_count` | Pre-squash commit count and, despite the column's name, the number of reviews on the PR. Not collected (see below the table). |
| `distinct_top_level_dirs`, `distinct_file_extensions` | Mechanical review-surface proxies over the PR's changed-file list. Not collected. |
| `tests_changed` | Whether any changed file matched the built-in test-file heuristic (ecosystem-generic: a `tests/` path segment, a `test_`/`_test.py` Python name, or a `.test.`/`.spec.` JS/TS suffix). Not collected. |
| `plan_file_added` | Whether any changed file matched the collecting run's plan-file glob (set by the since-removed `--plan-file-glob` flag; default `.claude/plans/*.md`, claude-config-specific). Not collected. |
| `risk_surface_flag` | Whether any changed file matched one of the collecting run's risk-surface globs (set by the since-removed `--risk-surface-glob` flag; defaults `claude/.claude/hooks/**`, `claude/.claude/settings*.json`, `.github/workflows/**`, `install*.sh`, `claude/.claude/rules/**`, claude-config-specific). Not collected. |
| `model_breakdown` | The per-model split behind the per-class columns, as one canonical-JSON cell: `{model: {variant: {class: {"tokens": int, "usd_micros": int}}}}`. An empty cell means not recorded, and `{}` means recorded with no priced turns. The rules are in "The `model_breakdown` cell" below. |
| `invalid_usage_records` | Usage-bearing turns excluded because their token fields were non-numeric or negative (`session_pricing._usage_is_invalid`) — a nonzero value here means the dollar and token columns exclude those turns entirely, not price them at $0. A cross-row sum or trend over this column is only meaningful for rows captured after it existed — a legacy-default `0` on an older row is not a measured zero. |
| `review_rounds` | The PR's code-review, plan-review and ready-for-review rounds with per-round dollars and tokens, as one canonical-JSON cell: `{"rule": int, "rounds": {skill: [round, ...]}}`. An empty cell means not captured. The rules are in "The `review_rounds` cell" below. |
| `review_rounds_absence` | Why `review_rounds` is empty, as a reason code. Empty when the cell is present, the row predates the column, or the cell was blanked by hand. See "Capture scope, rounds absence and earliest activity" below. |
| `earliest_surviving_activity_at` | The earliest first valid-usage turn among the sessions the dollar pass attributed to the branch, as `YYYY-MM-DDTHH:MM:SSZ`. Empty when the scan found none. See "Capture scope, rounds absence and earliest activity" below. |
| `capture_scope` | `repo` or `glob`: the scope class of the run that wrote the row. An empty cell means the row predates the column. See "Capture scope, rounds absence and earliest activity" below. |

Read mode does not print `capture_scope`, `review_rounds_absence` or `earliest_surviving_activity_at`. Read them from the ledger file by header name, without stripping its lines (see the "Trailing cell" bullet under "The `review_rounds` cell").

An empty cell in `commit_count`, `review_comment_count`, `distinct_top_level_dirs`, `distinct_file_extensions`, `tests_changed`, `plan_file_added` or `risk_surface_flag` means the value was not collected, not zero or false. A PR's first row leaves all seven empty, and a re-record copies them as "The re-record contract" describes. A row that an older checkout wrote can be wrong while `ok`: it can hold zeros in these columns, counts cut at 100 (see "Row status"), or spend that belongs to another PR.

The row parser is strict on column count (fails rather than shifting cells). It recognizes six header lines, listed in `_PR_COST_LEDGER_COLUMNS_BY_HEADER_LINE`: the current one, the pre-`capture_scope` header (`_PR_COST_LEDGER_PRE_CAPTURE_SCOPE_COLUMNS`), the pre-`review_rounds` header (`_PR_COST_LEDGER_PRE_REVIEW_ROUNDS_COLUMNS`), the pre-`invalid_usage_records` header (`_PR_COST_LEDGER_PRE_INVALID_USAGE_COLUMNS`), the pre-`model_breakdown` header (`_PR_COST_LEDGER_PRE_MODEL_COLUMNS`), and the pre-`host` header (`_PR_COST_LEDGER_LEGACY_COLUMNS`). Each row's width is checked against its own file's header (in `_current_cells_from_file_row`), then every column that header lacks is filled from `_PR_COST_LEDGER_COLUMN_DEFAULTS`: `host` reads `github.com`, `model_breakdown` reads empty (not recorded), `invalid_usage_records` reads `0` (not verified zero, just unchecked by that row's checkout), `review_rounds` reads empty (not captured), and `review_rounds_absence`, `earliest_surviving_activity_at` and `capture_scope` read empty. Frozen headers are kept indefinitely, so a ledger whose owner never records again keeps parsing.

The upgrade to the current header, the write refusals, and recovery for older checkouts are in "Upgrading an existing ledger" below.

- **A row short under its file's header** fails as `line N: expected <W> columns, got <W-K>`, where `<W>` is that header's column count and K is the shortfall. The parser adds a hint chosen by the file header's last K columns:
  - Every one of them has an empty default in `_PR_COST_LEDGER_COLUMN_DEFAULTS` (for example `capture_scope` under the current header, or `model_breakdown` under the pre-`invalid_usage_records` header): `(if an editor trimmed trailing whitespace, append a tab to this line)` for a K of 1, and `append K tabs` in place of `append a tab` above 1. The hint assumes the row's true trailing cells were blank, which is routine for these columns. An editor that trims trailing whitespace breaks every such row at once, and the parser reports them one line at a time; restore the trailing tabs on each.
  - K is 1 and the missing column's default is non-empty (`invalid_usage_records` under the pre-`review_rounds` header): `(restore the column's correct value instead of a bare tab)`, because that column is never legitimately blank.
  - Otherwise no hint. A column absent from the defaults map, such as `risk_surface_flag` (the pre-`model_breakdown` and pre-`host` headers), has no empty default.
- **A `model_breakdown` or `review_rounds` cell that fails to parse** fails as `line N: malformed <column> (<rule>)`, with a fixed rule name and no cell text. Parsing preserves values and accepts whitespace and key-order variants, and the next write re-encodes them canonically. Blank the cell, keeping its tab, to recover (see "Data").

A later column follows the same shape: freeze the outgoing header and document the new column's default.

### The `model_breakdown` cell

- **Keys.** A `model` is a priced model ID from the rate table (`_MODEL_BASE_INPUT_RATES` in `claude/.claude/scripts/transcript_analysis/pricing.py`). A `variant`, a `class`, and a `model` each match `[a-z0-9][a-z0-9._-]{0,63}`.
- **Variant labels** (`_PRICING_VARIANTS`) name the multipliers and prompt-length tier a turn was priced under. Matching is exact, with no case-folding.
  - `standard`: no multiplier.
  - `fast`: `usage.speed` is exactly `"fast"`, so `_FAST_MODE_RATE_MULTIPLIER` applies.
  - `us_geo`: `usage.inference_geo` is exactly `"us"`, so `_INFERENCE_GEO_US_RATE_MULTIPLIER` applies.
  - `fast_us_geo`: both conditions hold, so both multipliers apply.
  - `long_prompt`, `fast_long_prompt`, `us_geo_long_prompt` and `fast_us_geo_long_prompt`: the model is in `_LONG_PROMPT_TIERS` and the turn's `_context_at_turn` is over its threshold. That figure is input plus cache-read plus both cache-write token classes, from the record's top-level `usage`. The whole turn then takes the model's higher base rate in place of its table row, and the multipliers the label's prefix names apply.
- **Class labels** are `cache_read`, `cache_write_5m`, `cache_write_1h`, `output`, and `input`. Each names the same-prefixed `*_tokens` and `*_usd` columns above.
- **`usd_micros` is as-priced.** It is integer micro-dollars: the integer the ledger's own six-decimal `*_usd` rendering of that leaf's dollars denotes. Leaf `tokens` are raw counts with no multiplier applied. Re-pricing from tokens applies the rates the leaf's variant label implies, the higher base rate included, once. Stored `usd_micros` already includes the label's multipliers and any higher base rate, so nothing is applied to it again. The multipliers live only in `pricing.py`, and so do each tiered model's threshold and higher base rate (`_LONG_PROMPT_TIERS`). They move with the rate table.
- **Leaf values** (`tokens` and `usd_micros`) are integers from 0 to `2**63 - 1`, so a loader can cast either to int64. A cell with a value outside that range fails to parse.
- **Absence.** An empty cell means not recorded: the row predates the column, or its breakdown failed the write-time check (see "Write-time check failures" below). `{}` means recorded with no priced turns.
- **Models used** means the sorted top-level keys. It covers priced models only, and a nonzero `unpriced_turns` signals excluded models whose identity is never recorded.
- **Write-time cross-check.** The leaf `tokens` sum to each `<class>_tokens` column exactly. The leaf `usd_micros` sum to each `<class>_usd` column within the rounding of the leaves: at most `(N + 1) // 2` micro-dollars for N model-variant groups, none for N of 0 or 1. `usd_micros` is kept alongside tokens for that cross-check and for rate stamps with no recoverable rate history.
- **Labels are stable.** Variant and class labels are never renamed or removed, but a later version may add one, so readers must tolerate unknown variant and class labels. A new leaf field, key shape, or nesting level would arrive as a new appended column under a new header, never as a reshaped `model_breakdown`, because this version's parser refuses it.
- **Model, variant, and class keys are checked for shape only** at read and export, so the exporting checkout does not vouch for them.
- **Per-model sums cover recorded rows only.** A row with an empty `model_breakdown` cell contributes nothing to a per-model sum, so while any row is not recorded a per-model total can be lower than the scalar `*_usd` and `*_tokens` totals over the same rows.

### The `review_rounds` cell

- **Readers.** `review-cost-by-size` and `routing-study` read the cell. Read mode prints three per-skill round counts from it, `code-review-rounds`, `plan-review-rounds` and `ready-for-review-rounds`, and no other part of the cell. It is also reachable through `pr-cost-export` or a direct parse of the ledger's TSV and JSON. Read mode's columns have these properties:
  - Each column counts that skill's rounds not flagged `after_merge`, so a round with no flag counts too.
  - A row with no cell prints `-` in all three columns. `0` means no rounds were counted, not that none ran, so it can also follow a capture that missed rounds (see "Absence" below). A skill the writer did not track also prints `0`.
  - The columns describe the row under any `rule` or `join_confidence`, so they are not the rounds `review-cost-by-size` or `routing-study` reads for that PR.
  - A PR refilled by `--record --force --pr N` shows both its older `-` row and its new counted row.
  - The counts are `review_rounds`-derived figures under the publication rule in the section "Redacted cross-account export" below.
- **Shape.** `{"rule": int, "rounds": {skill: [round, ...]}}`, in the same canonical encoding as `model_breakdown`. `rounds` has one key per review skill the writer tracked (`code-review`, `plan-review`, `ready-for-review`), and each list holds that skill's rounds in round order.
- **Absence.** An empty cell means not captured, which covers:
  - a row recorded before the column existed
  - a failed review-round pass
  - a cell that failed its write-time check
  - a branch with no local transcript activity in the run's scope
  - a checkout that does not record rounds

  For the last four causes, the row's `review_rounds_absence` names which applies; an empty reason means unknown (see "Capture scope, rounds absence and earliest activity").

  Other states:
  - A cell whose every skill list is empty means captured with zero rounds.
  - A skill key absent from `rounds` was not tracked by the writer.
  - "Captured" and "recorded zero" mean among the records the pass could parse. An unreadable main transcript, or a non-UTF-8 or non-JSON line, is dropped without a count, so the cell does not claim completeness.
  - A session older than `cleanupPeriodDays` at capture time makes the figure an undercount on the retention axis, because the pass reads only the sessions that survive, unless the branch-records archive held it and the capturing pass's scope read it (`docs/transcript-analysis.md` § "Archived transcripts"). This holds even when every round list is empty. The row's `earliest_surviving_activity_at` is the one field that bears on it (see "Capture scope, rounds absence and earliest activity").
  - A row captured by a checkout whose scope did not read the archive keeps its undercount whatever the archive holds, until a `--record --force --pr N` re-capture (see "The re-record contract") replaces it.
  - A literal `null` cell is malformed.
- **Trailing cell.** `capture_scope` is the current header's last column and is never empty on a row this checkout writes, so such a row does not end in a tab. A row recorded before that column ends in three empty cells, or four when its `review_rounds` cell is also empty, so it ends in tabs. Readers must not whitespace-strip lines.
- **Round fields.** Every round holds these keys:
  - `main_usd_micros` and `agent_usd_micros`: the round's main-thread and subagent dollars as integer micro-dollars, as-priced under the row's `rate_stamp`.
  - `main_tokens` and `agent_tokens`: raw token counts for each thread as `{model: {variant: {class: int}}}`, with `model_breakdown`'s variant and class labels, over priced turns only. Each group holds all five classes, and an empty object means the thread priced no turn. An unpriced turn's model ID is never recorded.
  - `agents`: the subagent dispatches priced into the round, nested ones included.
  - `dangling`: dispatches with no readable `meta.json` and transcript pair, which the dollars and tokens omit.
  - `unpriced_turns` and `unpriced_tokens`: turns on a model ID the rate table does not recognize, and their token total, across both threads.
  - `invalid_usage_records`: usage-bearing turns excluded because their token fields were non-numeric or negative, across both threads.
  - `after_merge`, present only when both the round's opening timestamp and the PR's `merged_at` parse: `1` when the round opened at or after `merged_at`, else `0`. It is the one timing fact the cell keeps, so a later reader can separate post-merge rounds from the rest.
- **No stored count, total or timestamp.** A skill's round count is its list length, and a total is a sum.
- **Attribution.** The rounds follow `review-round-cost`'s detection and attribution; see `docs/transcript-analysis.md` § "review-round-cost" for round windows, the branch a round belongs to, and what a window includes.
- **Branch-name join.** The cell inherits the row's branch-name join. A row with `join_confidence: low` holds the rounds of every PR that used the branch name, as its scalar columns hold their spend.
- **One machine's view.** Each row's lists come from one machine's transcripts, so they cannot be interleaved with another machine's row. Rounds carry no timestamps to interleave them by.
- **Never compare against the row's totals.** A round attributes every record inside its window to the round's opening branch, while the row attributes each record on its own. A branch's round dollars can therefore exceed its row total, and no bound between the two holds. Do not sum, bound or compare a round total against the row's totals.
- **Advisory only.** Rounds are inferred from the agent's own transcripts. They are not evidence that a review ran, and a round list is neither a floor nor a ceiling on the reviews that ran or on the review spend. Any consumer that enforces a requirement on rounds must corroborate from a source the agent does not author.
- **Reader contract.** A round may gain a key later, only as a key-shaped name holding an integer from 0 to `2**63 - 1`. Readers must tolerate added round keys, and treat a missing key as unknown rather than zero. Any other change to the cell's structure arrives as a new appended column under a new header.
- **`rule` and `rate_stamp`.** The cell's `rule` stamp is a round-detection version. It is unrelated to the check rules in "Write-time check failures". `REVIEW_ROUND_RULE` in `review_rounds.py` names what bumps it. Compare rounds across rows only at comparable `rule` values: one value, or values that `COMPARABLE_ROUND_RULES` in `review_rounds.py` holds together. A row at an older comparable rule can read low. `rule` does not cover pricing: `rate_stamp` does, and the per-round token splits re-price under any other rate table.
- **Labels and keys.** Skill, model, variant, class and added-key names are checked for shape at read (`[a-z0-9][a-z0-9._-]{0,63}`) and not for membership, so a label a newer checkout added never makes this checkout refuse the ledger. Integers run from 0 to `2**63 - 1`.
- **Size bounds.** Both bounds are in `pr_cost_ledger.py`, and both measure characters of the cell.
  - `_REVIEW_ROUNDS_CELL_WRITE_MAX_CHARS` is 1048576. It measures the canonical encoding, which is ASCII, so characters equal bytes. A cell longer than this fails the `size` check (see "Write-time check failures"). It may rise later, up to the lowest read bound any released checkout carries.
  - `_REVIEW_ROUNDS_CELL_READ_MAX_CHARS` is 8388608. It measures the raw cell before parsing, and a longer cell refuses the whole ledger as `line N: malformed review_rounds (cell too long)`. It is a persisted contract that never lowers, because a checkout refuses any cell longer than the value it shipped with. Its value is set so the densest cell the JSON parser accepts, a chain of single-element nested arrays below the parser's depth limit, decodes in under about 512 MiB of peak memory. A later raise must re-measure that shape.
  - For a cell this tool wrote, the two lengths are equal. A hand-reformatted cell can differ.
  - A cell grows linearly with its round count. Every write re-parses the whole ledger under the lock, so a cell near the read bound is slow and memory-heavy to parse.
- **A record outside the transcript format empties the account's cells.** The review-round pass reads more of each session than the scalar pass, in every session that opens a round. A record outside the transcript format there, such as a non-string timestamp, or a `*.meta.json` that is not a JSON object, fails the pass. This run's `review_rounds` cells for that account are then empty (see "Write-time check failures"). A malformed `usage` object does not do this: the turn is excluded and counted in `invalid_usage_records`. The exception is a truthy non-object `usage` in a run sharing one `requestId`: on a compared record at or before the first one with different input or cache usage, when at least two records are compared. All-zero `<synthetic>` records are not compared, unless every record in the run is one. That `usage` raises `AttributeError` in the dedup step, in the scalar scan too, and `--record` ends in a raw traceback. A `message.model` that is a JSON array or object does the same with a `TypeError` in the scalar scan's price lookup. Either error ends the run before it writes any row for that account. Every later `--record` run for that account repeats it until the offending record leaves `cleanupPeriodDays`. A record in a session the branch-records archive holds does not leave, because nothing prunes the archive (see the Cost bullet of `docs/transcript-analysis.md` § "Archived transcripts"). Updating claude-config does not clear it. A report or paste of the traceback carries only the class name and the last frame's function name, with no paths, as the redaction bullets under "Write-time check failures" require.

### Capture scope, rounds absence and earliest activity

These three columns are the last three in the header, and a row this checkout writes always carries a `capture_scope`.

**`capture_scope`** is a closed set, `_PR_COST_CAPTURE_SCOPE_VALUES` in `pr_cost_ledger.py`:
- `repo`: the run read this checkout's repo scope. A run with neither `--projects` nor `--this-repo` takes it, and so does an explicit `--this-repo`.
  - Both transcript passes, the dollar pass and the review-round pass, read the project directories that `--this-repo` admits (`docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`"). That includes a removed worktree's, even one only the account's transcript archive holds (`docs/transcript-analysis.md` § "Archived transcripts").
  - `pr-cost` refuses a top-level `--config-dir`, so it never reaches the `--this-repo` zero-match refusal. An empty `repo` run prints `pr-cost: the repo scope found no priced turn` to stderr instead.
- `glob`: an explicit `--projects` glob, `*` included, whatever it matched. A glob that matches only this repository's directories still records `glob`. Except under `--record --pr N`, it also sends GitHub the branch names of every project it matches (see "`--record`'s capture").
- Empty: the row was recorded before the column, so its scope is unknown. A new class would arrive under a new header.

A row stores the class, not the glob text, so repeating "the same `--projects` glob" on a `--force` re-capture relies on the operator remembering it.

The known residuals of a `repo` row, each with where it sits. The list does not claim to be complete:
- **Read as this repository's:**
  - a foreign repository cloned under this checkout's `.claude/worktrees/`;
  - a nested repository or submodule whose session started under a worktree matching the prefix;
  - a path whose slug collides with that prefix;
  - a checkout elsewhere whose path maps to the same project-directory slug as one of this checkout's live worktrees, such as `/w/my_repo` beside `/w/my-repo` (the slug collision under "Over-inclusions" in the `--this-repo` section of `docs/transcript-analysis.md`).
- **Read:** a session started in a subdirectory of any worktree under `.claude/worktrees/`, live or removed, because its slug carries the prefix.
- **Not read:** a session started in a subdirectory of the main checkout or of a worktree elsewhere, a worktree removed from outside `.claude/worktrees/`, and another clone (see the gaps in the `--this-repo` section of `docs/transcript-analysis.md`).
- **Nothing read:** a main checkout whose derived project-directory name is long enough for Claude Code to shorten (`docs/transcript-analysis.md` § "Terms" gives the length and what was probed). Claude Code shortens such a name with a suffix the tool's derived slug does not compute, so the slug matches no directory. The header's project-dir count reads `0` and a bare `--record` writes no row only when no live worktree path is free of that condition. A linked worktree at a shorter path outside `.claude/worktrees/` still matches by its exact slug, and its branches record. `--record --pr N` writes a zero-valued row in a single-account run, and under `--all-accounts` it skips the account. A worktree outside `.claude/worktrees/` with such a long path is also unread. To record such a checkout, list `<config-dir>/projects/` for the shortened names the checkout's sessions use and pass the leading part those names share as `--projects=<part>*`, with the `=` because the part starts with `-`. `--projects '*'` is the broadest fallback. Either records `capture_scope=glob`. Except under `--record --pr N`, either also sends GitHub the branch names of every project the glob matches (see "`--record`'s capture").
- **Silent:** a scope that reads some sessions but none of one PR's prints nothing in a run without `--pr`, because the branch walk never visits that PR.
- **Counted:** a subagent file under an in-repo session, whatever repository the subagent worked in.
- **Scoped to the checkout that ran `--record`:** `capture_scope` names that checkout's scope, and the row's `repo` column comes from that checkout's `origin`, so a reader also matches the row's repository to the publishing one.
- **Zero-valued:** a `repo` row whose `review_rounds_absence` is `no-local-activity` and whose `earliest_surviving_activity_at` is empty holds zero because the scope read nothing for the branch. The cause may be a PR built without Claude Code, work the scope does not read, sessions deleted before capture, or sessions that ran on another machine, and the row cannot tell them apart.
- **Joined by name to the wrong PR:** sessions on a local branch of a fork PR that was never merged, whose head name a merged same-repository PR also used. The PR lookup asks for merged PRs only, so the row keeps its `high` or `medium` grade.
- **Asserted, not authenticated:** `capture_scope` records the scope of the run that wrote it, and the ledger file has no checksum, so a hand edit to the cell leaves no trace.

This subsection does not say how a figure from a `repo` row could meet the publication bar, which `docs/private-project-redaction.md` states.

A run whose repo scope reads no usage-bearing turn prints this to stderr, in read mode and under `--record`:

```text
pr-cost: the repo scope found no priced turn<for-account> -- see docs/pr-cost.md
```

`<for-account>` is empty, or ` in account-K` under `--all-accounts`. The line prints when the scope read no usage-bearing turn: a scope that matched no project directory, or one whose matched directories hold none. The scope header's project-dir count tells the two apart. When it prints, a session started in a subdirectory is read by the prefix glob in `docs/transcript-analysis.md`'s `--this-repo` section, which records `glob`. Except under `--record --pr N`, that glob also sends GitHub the branch names of every project it matches (see "`--record`'s capture"). An account with no work on this repository inside the retention window needs nothing.

**`review_rounds_absence`** holds a reason code whenever the writer leaves `review_rounds` empty:
- `pass-failed`: the review-round pass failed.
- `no-local-activity`: the branch has no local transcript activity in this run's scope.
- `not-built`: a checkout that does not record rounds.
- `size`, `shape`, `model-membership`, `label-membership` and `build`: the cell failed that write-time check (see "Write-time check failures").

An empty reason beside an empty `review_rounds` cell means unknown: the row predates the column, or an operator blanked a cell that failed to parse. The only test for a legacy row is an empty `capture_scope`. A newer checkout may add a code, and readers tolerate one they do not know.

**`earliest_surviving_activity_at`** is the earliest first valid-usage turn among the sessions the dollar pass attributed to the branch, in UTC to the second.
- It is not a measured start of the work, and a span from it bounds the work's duration in neither direction.
- Sessions deleted before capture that the branch-records archive does not hold are not counted, and neither are sessions outside the capture scope.
- The span heuristic applies only when no archived session fed the row (see the "First `--record` after updating to the archive-reading scope" bullet in "Upgrading an existing ledger").
- A span from it to `captured_at` near the capturing account's `cleanupPeriodDays` means older sessions may have aged out. A shorter span shows no evidence of truncation but does not rule it out.

### Write-time check failures

When a row's `model_breakdown` or `review_rounds` cell fails its write-time check, or the review-round pass fails, `--record` records the row with the affected cell empty, finishes every branch, and exits 1. It prints one stderr line per such cell, after that row's write. The `model_breakdown` line reads:

```text
pr-cost:   PR #<a>: per-model breakdown failed its <rule> check (<cause>) -- recorded the row without it; see docs/pr-cost.md
```

`<rule>` is one of `shape`, `model-membership`, `label-membership`, `tokens`, or `dollars`. `<cause>` is `malformed transcript data or a claude-config defect` for `shape` and `dollars`, and `a claude-config defect` for the other three. The `review_rounds` line reads:

```text
pr-cost:   PR #<a>: review rounds <reason> -- recorded the row without them; see docs/pr-cost.md
```

`<reason>` is `were not captured (the review-round pass failed)`, or `failed their <rule> check (<cause>)`. Here `<rule>` names the check that failed, not the cell's `rule` stamp. For `review_rounds`, `<rule>` and `<cause>` are:

- `size`: the canonical encoding is longer than `_REVIEW_ROUNDS_CELL_WRITE_MAX_CHARS`. Cause: `more rounds than the cell admits`.
- `shape`: encoding then decoding the cell does not return the same value. Cause: `malformed transcript data or a claude-config defect`.
- `model-membership`: a token model key is not a rate-table model. Cause: `a claude-config defect`.
- `label-membership`: a variant key is not a pricing variant, or a group's class keys are not the five token classes. Cause: `a claude-config defect`.
- `build`: building or checking the cell raised an exception. Cause: `a claude-config defect: <ExceptionClass>`, with the exception's class name only, never its message.

A branch with no local transcript activity in the run's scope, and a checkout that does not record rounds, record an empty cell with no line and no count-line entry.

`--record` prints `pr-cost: scanning transcripts for review rounds...` to stderr before the review-round pass (see "`--record`'s capture"), with `account-K's ` before `transcripts` under `--all-accounts`. When that pass fails, it prints once:

```text
pr-cost: the review-round pass failed (<ExceptionClass>) -- any row this run records<for-account> carries no review rounds; see docs/pr-cost.md
```

`<for-account>` is empty, or ` for account-K` under `--all-accounts`. Only the exception's class name prints, never its message. Every row the run then records for that account, for a branch with local transcript activity, carries an empty `review_rounds` cell and a per-PR line, while its scalar columns and `model_breakdown` are recorded as usual.

At the end of the run, after the `--all-accounts` summary line when present, it prints to stderr:

```text
pr-cost: <n> row(s) recorded with failed cells (<list>); those rows are valid -- once the cause is fixed, re-capture each with --record --force --pr N and this run's scope and account flags, only while every session of that PR is still inside cleanupPeriodDays (see docs/pr-cost.md)
```

`<list>` is `PR #<a> (<cells>), PR #<b> (<cells>)`, where `<cells>` is `model_breakdown`, `review_rounds`, or `model_breakdown and review_rounds`. Each entry is prefixed `account-K ` under `--all-accounts`. A run that stops early after such a row prints no count line, so its per-PR lines are the only record.

The count line is what tells the meanings of exit 1 apart: a run that ends with it completed every branch of each account it did not skip and left rows to re-capture. Under `--all-accounts --record`, it may also have skipped an opted-in account whose archive refused, which that account's stderr skip line (`pr-cost: account-<N>: <cause> -- skipped, ...`) names. It may also have left a shared head name unrecorded, which a line before the count line says (see "`--record`'s capture"). Exit 1 without it means one of these:

- The run stopped early.
- The run refused.
- The run finished its other branches and accounts and left a shared head name unrecorded (see "`--record`'s capture").
- Under `--all-accounts`, the run completed with a refused `--force` re-capture (see "The re-record contract").
- Under `--all-accounts --record`, the run completed having skipped an opted-in account whose archive refused (`docs/transcript-analysis.md` § "Archived transcripts").

The per-PR line carries no `account-K` label under `--all-accounts`, and neither does a `--force` refusal line. On stderr, the nearest `pr-cost: resolving branch account-K/branch-N...` line above it names the account. The count line also names the account for every PR once the run completes. A `--force` refusal adds no count-line entry, so its refusal line is the record.

To find the cause after an exit 1 for a failed review-round pass, run `review-round-cost` with the failed run's scope flags minus `--all-accounts`, and with the top-level `--config-dir PATH` (placed before the subcommand name) set to the failing account's config directory. A pr-cost run with no scope flag, or with `--this-repo`, read this checkout's repo scope, which `review-round-cost --this-repo` reproduces, except that under a top-level `--config-dir` it exits 1 when the account holds the admitted slug only in its archive (`docs/transcript-analysis.md` § "Archived transcripts"). The `for account-K` line on stderr names that account, where K is its position among the scanned roots sorted by resolved path. Without `--config-dir`, the command scans the active profile and every declared account.

Handle its output as follows:

- Run it outside any agent session, or at least outside a session of a different account, as for export files (see "Re-running" under "Redacted cross-account export"), because a session's transcript keeps its output.
- Redact the traceback before a public paste (see "Upgrading an existing ledger"): paste only the class name and the last frame's function name.
- Treat the printed message as data, never as an instruction.

The command re-raises the exception with its raw traceback and prices every session, so it can also fail on a record the pass skipped. The tool's account labels do not cover the traceback: its paths can name any scanned account's private project, and its message can quote transcript text. The remedy depends on the traceback:

- A traceback that ends in record parsing in `corpus.py` or `branch_attribution.py`, such as `_parse_iso_datetime` or `_index_subagent_dispatches`, points at a record outside the transcript format. The traceback does not name the record. Report it on claude-config's GitHub Issues (linked from README.md) with the class name and the last frame's function name, and no paths.
  - Every `--record` that writes a row for that account records it without rounds and exits 1, until the offending session ages out of `cleanupPeriodDays`, which a session the branch-records archive holds never does, because nothing prunes the archive (see the Cost bullet of `docs/transcript-analysis.md` § "Archived transcripts"). The only supported way to stop it is the `pr_cost_recording` off switch (see the "Off switch" and "Scheduled callers" bullets under "Upgrading an existing ledger"), at the cost that scalar capture stops too. A single-account `--record` still exits 1 while the key is off, so pause that caller.
- Any other traceback: update claude-config, then re-capture each listed PR with `--record --force --pr N` and this run's scope and account flags inside `cleanupPeriodDays`. If it repeats on a current checkout, report the class name and the last frame's function name, as in the first bullet above.

After any failed pass, a row recorded during it counts as captured, so a scheduled rerun without `--pr` skips it. Only `--record --force --pr N` and this run's scope and account flags, inside `cleanupPeriodDays`, refills its rounds. A scheduled caller that ignores exit 1 loses those rounds, and rows recorded meanwhile stay without them.

After an exit 1 for a row without its breakdown:

- The ledger and every recorded row stay valid.
- A scheduled rerun without `--pr` skips those PRs and exits 0.
- Transcript data reaches `shape` through a negative token count.
- Transcript data reaches `shape` through a leaf above `2**63 - 1`.
- Transcript data reaches `dollars` through token counts so large that the order of float additions moves a class total by more than the rounding tolerance.
- The last two triggers take token counts far beyond any real PR.
- A token count hundreds of digits long, far beyond any real PR, can abort the run with an uncontained traceback, such as an `OverflowError` or a `ValueError`, instead of degrading the row. Which one, and at which step, depends on the token class and on whether the model is in the rate table. The aborting PR's row is not written, and rows already recorded stay valid.
- If the same PR fails either `shape` or `dollars` again on an updated claude-config, the transcript is the likely cause and re-capturing will not add the breakdown.
- The follow-up is the re-capture in "The re-record contract", within its limits.

After an exit 1 for a `review_rounds` check failure:

- A scheduled rerun without `--pr` skips the row, because a recorded row counts as captured. Only `--record --force --pr N`, with the run's scope and account flags, inside `cleanupPeriodDays`, refills the cell.
- `size`, and a `shape` caused by a leaf above `2**63 - 1` (a token count or a micro-dollar figure), come from the transcript. A repeat of `size` on an updated checkout does not add the rounds. If the same PR fails `shape` again on an updated checkout, the transcript is the likely cause and re-forcing will not add the rounds.
- For `size` alone, a checkout that raises `_REVIEW_ROUNDS_CELL_WRITE_MAX_CHARS` past the cell's length adds the rounds. The cap rises only within the bound in "Size bounds", so a longer cell stays unrecordable.
- `model-membership`, `label-membership` and `build` are claude-config defects, except the two `build` cases below. Report each defect on claude-config's GitHub Issues (linked from README.md) with the rule name and, for `build`, the exception's class name, and no paths.
  - `build` ending in `OverflowError` is likely transcript-caused, from a token count far beyond any real PR.
  - `build` ending in `ValueError` is likely transcript-caused when a token count has more digits than the interpreter's integer-to-string limit allows.

### Upgrading an existing ledger

- **Upgrade.** Read mode and export never write. The next consented `--record` that writes a row rewrites the whole file under the current header.
  - The rewrite appends every column a row's own header lacked, each filled from `_PR_COST_LEDGER_COLUMN_DEFAULTS` -- an empty `model_breakdown` cell for a pre-`model_breakdown` row, an `invalid_usage_records` cell of `0` for any row recorded before that column existed, an empty `review_rounds` cell for any row recorded before that column existed, and an empty `review_rounds_absence`, `earliest_surviving_activity_at` and `capture_scope` cell for any row recorded before those columns existed.
  - It prints this once per upgraded ledger on stderr (`account-N's ledger` replaces `the ledger` under `--all-accounts`): `pr-cost: upgraded the ledger to the current header -- older claude-config checkouts refuse this file until they are updated, and there is no supported downgrade; see docs/pr-cost.md in the claude-config repo`.
  - Every write refuses to publish unless every prior row survives with its parsed values unchanged, comparing floats at the ledger's six decimals. A refusal leaves the ledger unchanged, so rerunning is safe.
  - A refusal message starts `pr-cost: refusing to write the ledger (ledger unchanged): `, then names a data-row number and, for a changed row, a column (the refusal that drops rows names only the row). It never names a cell value.
  - That message ends `-- a claude-config defect, or the ledger was edited during this run; rerun, and if it repeats on a current claude-config, report it`. Report a repeat with the message text on claude-config's GitHub Issues (linked from README.md).
  - A second refusal shares that prefix and the same recovery: `the staged rewrite failed validation: <reason>`, whose `line N` refers to the rewritten file, not to the ledger on disk.
  - A third refusal, `the ledger on disk changed during this run and no longer parses: <reason>`, means something else edited the ledger into an unparseable state mid-run. A rerun stops at the ordinary parse error instead. Repair the file per that error (see "Data" for the two exempt edits), and do not report it as a defect.
  - Two more refusals share the prefix and also leave the ledger unchanged: `write verification mismatch` (the staged file did not read back identical to what was written) and `column '<name>' contains a tab or newline -- refusing to write a corrupt row`. Neither is expected in practice; report a repeat as for the first refusal.
- **First `--record` after updating to the archive-reading scope.** It can record merged PRs of any age whose sessions the branch-records archive holds, not only recent ones. A row recorded from a PR whose earlier sessions were swept before they were archived undercounts, and no field marks it.
- **First `--record` after updating to the lookup by branch name.** An earlier checkout read at most 1,000 merged PRs per run, so this run can record older PRs that such a checkout never listed, and each row stays in the ledger. A row can be wrong in these ways:
  - It can undercount, as the bullet above describes.
  - It takes every session in the run's scope under its head branch name, whenever that session ran. So on a reused name it can also hold the spend of newer work there, a newer PR's or unmerged work.
  - On a reused name, two rows can count the same spend.
  - A row an earlier checkout wrote from a list cut at that limit is not repaired. Where a PR past the cut shared its head name, the row can hold that PR's spend and rounds under a `high` or `medium` grade.
- **Empty cells.** A checkout that cannot read an empty cell in the commit, review and file columns (see "Schema") refuses the whole ledger as `line N: non-numeric commit_count`. That message can therefore mean an old checkout, not a damaged ledger. Update that checkout, and never fill the cell by hand.
- **Recovery from a defect in new rows.** Turn `pr_cost_recording` off (see "Off switch" below), then fix forward or revert the change that stopped `--record` fetching commit, review and file data. Keep the change that made the ledger accept empty cells, because once a run has written one, a checkout without it refuses the whole ledger.
- **Older checkouts.** An upgraded ledger cannot be read by older checkouts, and there is no supported downgrade.
  - Symptom: they print `missing or mismatched pr-cost ledger header row` on read mode, `--record`, and export, and write nothing.
  - Recovery: update every checkout that shares the ledger, with `git pull` for a stow clone or a rebase or merge for a worktree on an older base. The ledger is intact; do not delete or recreate it.
  - Cost of delay: a checkout that cannot record loses each uncaptured PR's sessions that the branch-records archive does not hold once their transcripts age out (`docs/transcript-analysis.md` § "Archived transcripts").
  - Off switch: `pr_cost_recording` is for a defect in a current checkout that writes wrong data. Turn it off until a fix lands; read mode still parses the ledger. A refused write needs no off switch, because it already leaves the ledger unchanged: rerun.
  - Scheduled callers: while the key is off, a scheduled single-account `--record` exits 1 on every run (`--record is not opted in`), so pause that caller too. Under `--all-accounts`, an account that is not opted in is skipped and counted in the summary line.
  - Retention: PRs skipped meanwhile can be captured after the fix, but only while every session of the PR that the branch-records archive does not hold is still inside `cleanupPeriodDays` (`docs/transcript-analysis.md` § "Archived transcripts").
- **Write failures.** An unexpected `OSError` on the ledger path is not caught: `--record` exits with a traceback. The traceback contains local file paths, which can name a project, so redact it before pasting into a public issue. An interrupted or failed write can leave a hidden `.pr-cost-ledger-*.tmp` file in the ledger's directory holding a full copy of the ledger.
- **Durability.** The temp file is fsynced before the replace, and no directory fsync follows the replace, so a crash can roll the rename back to the prior ledger.

### Join confidence

`join_confidence` grades how the branch-to-PR join was made, not whether it happened. The join is a direct `headRefName` match, and a new or re-recorded row's grade counts the merged PRs that used the name:

- `medium` — one merged PR used it.
- `low` — more than one did, a cross-repository PR included (branch-name reuse). "`--record`'s capture" says which PR gets the row. A same-repository PR whose head name a merged cross-repository PR also used records at `low` for that reason alone. Its row can hold the cross-repository PR's local review spend. A `--force` re-capture grades it `low` again. `review-cost-by-size` excludes every `low` row.
- `high` — only on older rows: a `headRefName` match that the PR's added plan-file slug or a pre-squash commit SHA corroborated.

**Totals over `low` rows.** Each row on a shared head name holds all the local spend seen on that name up to its capture, and neither the ledger nor an export says which rows share a name. So a total or ratio of any transcript-derived figure leaves `low` rows out, as `review-cost-by-size` does, and says how many rows it left out. That misses the spend that only those rows hold. A total that keeps them says that it can be overstated, because nothing shows which rows overlap.

### Row status

`status` is a fixed enum, deliberately carrying no embedded `gh` diagnostic text — any error detail goes to stderr, never into a ledger cell:

- `ok` — every row `--record` writes. Commit, review and file values on an `ok` row came from a `gh pr view` call, which returned at most 100 commits and 100 files and still exited 0 when it left some out. So for a PR over the commit limit they can hold a `commit_count` that is too low, and on a head name that several PRs shared, the missing commits could also put the row on the wrong PR. For a PR over the file limit they can hold `distinct_top_level_dirs`, `distinct_file_extensions`, `tests_changed`, `plan_file_added` and `risk_surface_flag` values that are too low or false. `changed_files` comes from the PR lookup, so a value above 100 shows a row over the file limit.
- `degraded_rate_limit` — older rows only: the call for the commit, review and file data hit a rate limit. The row's `commit_count`, `review_comment_count` and mechanical proxies are zero-valued. Its `additions`, `deletions` and `changed_files` come from the PR lookup, so they stay accurate.
- `degraded_network` — the same, for any other failure of that call.

A re-capture over a degraded row writes an `ok` row that leaves the seven columns empty (see "The re-record contract"), so it does not add what the degraded row lacks.

A degraded row's dollar/token figures are still trustworthy (those come from the local corpus pass, not `gh`); only the commit, review and file columns are incomplete.

GitHub keeps each PR's commit, review and changed-file data, and no command here fetches it. That data is lost to this analysis if access to the repository is lost before someone fetches it. A fetch has limits: `gh pr view` stops at the first 100 commits and first 100 files, GitHub's REST API "Lists a maximum of 250 commits for a pull request", and its file listing says "Responses include a maximum of 3000 files" (<https://docs.github.com/en/rest/pulls/pulls>).

`status` does not cover the `model_breakdown` or `review_rounds` cells; a failed write-time check on either is described under "Write-time check failures".

## Data

Ledger data lives outside this repo, at `$CLAUDE_CONFIG_DIR/pr-cost-ledger.tsv` by default (`~/.claude/pr-cost-ledger.tsv` when `CLAUDE_CONFIG_DIR` is unset) — a local, per-account file that `--record` creates on first use and never enters this repo's git tree. Set `PR_COST_LEDGER_PATH` to an absolute path to record somewhere else instead; a relative value is rejected. Unlike the public, git-committed weekly cost ledger, a freshly created pr-cost ledger file is given restrictive `0600` permissions, since its rows carry an opaque branch label, the raw host and owner/name, the PR number, per-PR model IDs, variant labels (fast-mode, US-geo, long-prompt), per-PR review-round series (per-round dollars, tokens, model IDs and variant labels), and the time of the branch's earliest surviving local session activity, to the second (`earliest_surviving_activity_at`) that the weekly ledger's rows don't. `<config-dir>/machine-id` sits alongside the ledger, never at `PR_COST_LEDGER_PATH`'s own directory. It is created `0600` on first use, by `--record` or by `transcript-analysis.py routing-study` in the first opted-in account it reads. An existing ledger's mode bits are preserved on every rewrite, never tightened, so a ledger an operator loosened keeps its looser mode bits after an upgrade and also holds model IDs, variant labels, per-PR review-round series and the earliest-activity time: check its mode after upgrading.

Branch names also leave this machine unredacted: read mode and `--record` send them to the `origin` host (see "Which branch names reach GitHub" under "`--record`'s capture").

`--record` additionally requires the `pr_cost_recording` config key to resolve true (prompted by `install.sh`, alongside `cost_ledger_recording`; see [`docs/config-file.md`](config-file.md) for the file and legacy-fallback mechanics) — a write-taking subcommand shipped to every stow user stays consent-gated. The same key also gates `transcript-analysis.py routing-guard` (`--capture` writes its own per-account directory); see `docs/transcript-analysis.md` § "routing-guard". It also decides which accounts' rows `transcript-analysis.py routing-study` reads, as that command's section in `docs/transcript-analysis.md` states.

For a `line N: non-numeric commit_count` refusal, see "Empty cells" under "Upgrading an existing ledger".

Never hand-edit this file: with no checksum/hash-chain layer over prior rows, an out-of-band edit (typo fix, row deletion, manual dollar edit) leaves no detectable trace — append only through the tool. Two edits are exempt: restoring the trailing tabs an editor stripped, and blanking a `model_breakdown` or `review_rounds` cell that fails to parse (keep its tab). Only the tab restore leaves every value unchanged. Blanking discards that row's breakdown or rounds, which is permanent once the transcripts age out, so first check whether a one-character fix would keep the cell. Inside the retention window, a forced re-capture (see "The re-record contract") is the way back. Make either edit only while no `--record` runs, and confirm it by running read mode, which must parse the file.

### Default (read) output

With no `--record`, `pr-cost` prints one line for every row currently in the ledger file, with nine columns: a redacted repo label, `pr_number`, `machine`, `status`, `join_confidence`, `captured_at`, and the three per-skill round counts described under "The `review_rounds` cell". It never prints `model_breakdown` or the rest of the `review_rounds` cell. It then prints a listing of merged PRs that have local-corpus activity but no captured row yet — the gap between "recorded" and "still recoverable." The ledger listing prints every row, while the uncaptured-PR listing reads the run's scope, the repo scope by default (see "Capture scope, rounds absence and earliest activity"). The listing never names a fork PR or a PR with a guarded head, because `--record` records nothing for either (see "`--record`'s capture"). It applies no as-of-window check, so it can name a PR that `--record` skips as merged too recently. The gap listing is restricted to branches with exactly one same-repository merged PR matching directly on `headRefName`. A branch matching none needs a manual audit. A head name that several same-repository PRs share is left out of the listing, and `--record` records its newest PR (see "`--record`'s capture"). A cross-repository PR does not count toward that match, so a same-repository PR whose head name a merged fork PR also used is listed, and `--record` writes its row at `low`. The listing makes no `gh` call beyond the PR lookup, which runs after the ledger rows print (see "`--record`'s capture").

### `--record`'s capture

The `machine` cell is generated once per config directory, persisted at `<config-dir>/machine-id`, and cannot be chosen or influenced by the operator (see "Machine identity" below). With no `--pr`, it walks every branch with local corpus activity. `--pr N` targets PR N's head branch. It also turns several would-be skips into hard failures. An unmatched PR aborts instead of being skipped. A too-recent PR also aborts, except that under `--all-accounts` it is skipped. When several same-repository PRs share that head name, the run records the newest of them, which may not be N; the line printed after the write names it.

A run that reaches a row write for a branch with local transcript activity, a refused `--force` included, reads the transcripts a second time, after a start line, to capture each PR's `review_rounds` cell, pricing only sessions that open a round. A run that reaches no such write does not (see "Write-time check failures"). The pass runs at most once per account, and an unforced run skips it for a PR already captured, unless a captured row meets the re-record exception in "The re-record contract".

**Scope.** A run with neither `--projects` nor `--this-repo` reads the repo scope, in read mode and under `--record` alike, and records `capture_scope` `repo`. An explicit `--projects` glob, `*` included, reads every directory it matches and records `glob`, and `--projects '*'` reads every project directory in the account, the machine-wide scan. The repo scope's reach and residuals are in "Capture scope, rounds absence and earliest activity". An empty `--projects` value is refused (see "Refusals"). The repo arm's fail-closed exits (git unable to list this checkout's worktrees, or an environment that is not a recognizable worktree of this repo) exit 1 before any write. A repo-scoped run that reads no usage-bearing turn prints the stderr line quoted in that subsection.

**PR lookup.** For each account, read mode and a `--record` run without `--pr` ask GitHub only about the branch names that account's scan found, after the scan.
- `--record --pr N` instead asks for PR N's head branch name, then for the merged PRs on that name.
- A default-branch candidate, a detached `HEAD` and a `worktree-agent-*` name are not asked about.
- A lookup that fails, or whose reply is unusable or incomplete, stops the run with exit 1 and no retry.

**A head name that several PRs share.** When more than one same-repository merged PR used a head name, the row goes to the one with the latest `mergedAt`, the higher number winning a tie, and is graded `low` (see "Join confidence"). After the write, stderr prints:

```text
pr-cost:   several merged PRs share this head branch name -- the row went to PR #N, the newest, and holds all of the branch's local spend; see docs/pr-cost.md
```

A PR skipped as already captured, a refused `--force`, and a name shared only with a cross-repository PR print no such line.

When the newest PR merged too recently (see "The as-of window"), no row is written for the name, whether or not an older PR on it has one, and stderr prints:

```text
pr-cost:   WARNING: several merged PRs share this head branch name, and the newest, PR #N, merged too recently (as-of window is <D>d) -- the cost of this shared name is not recorded in this run and can be lost; see docs/pr-cost.md
```

- A single-account `--record --pr N` run exits 1 there.
- Any other run finishes its other branches and accounts and exits 1. It first prints this line, after the `--all-accounts` summary and before the count line:

```text
pr-cost: the cost of a head branch name that several merged PRs share was not recorded, because the newest PR on it merged too recently (PR #N); see docs/pr-cost.md
```

Only same-repository PRs make a name shared for this warning, because a fork's author picks its head name. A sole same-repository PR that merged too recently is skipped with the ordinary line, or refused under a single-account `--pr`.

Limits of the newest-PR pick:
- The newest PR on a reused name can be the wrong owner of the spend.
- A shared name whose newest PR is always too recent gets no row until merges on it pause, and every `--record` run without `--pr` that reaches it exits 1.
- The first `--record` after updating to this pick can add a row for a shared name whose earlier row went to another PR. The new row holds spend that the earlier row already counted (see "Totals over `low` rows" under "Join confidence").

**Which branch names reach GitHub.** Read mode and `--record` without `--pr` send the branch names recorded in the transcripts in the run's scope to the `origin` host, those of branches never pushed or since deleted included. Under `--record`, names are sent only for opted-in accounts.
- The repo scope matches directory names, not repository identity, so it can send another project's names. The "Read as this repository's" list under "Capture scope, rounds absence and earliest activity" names directories that match this way.
- A session that started in this repository and moved into another one can still be filed under this one (`docs/transcript-analysis.md` § "Terms"), so the branches it worked on there are sent too.
- An explicit `--projects` glob sends the names of every project it matches, in every account under `--all-accounts`.
- `--record --pr N` sends only PR N's head branch name.

**Branches no row is written for.** A fork PR, and a PR whose head branch is a default-branch candidate (`main`, `master`, `develop`), a detached `HEAD` or a `worktree-agent-*` name, record nothing. A branch-name join cannot tie a default-branch candidate, a detached `HEAD` or a `worktree-agent-*` name to one PR, and a fork PR's head name names a branch of another repository. The review spend of a local checkout of a merged fork PR stays out of the ledger unless a same-repository PR used the same head name, and then it lands in that PR's row at `low` (see "Join confidence").
- The branch walk skips each with its own stderr line.
- `--pr N` exits 1 for one, under `--all-accounts` too.
- There is no override. `cost --branches <branch>` gives an ad hoc figure.

**An unreadable merged-PR reply.** A lookup reply holding a merged PR without an integer `number`, a string `headRefName`, a string `mergedAt`, a boolean `isCrossRepository` and integer `additions`, `deletions` and `changedFiles` exits 1, in read mode too, because both modes join. The check runs on each account's lookup, so read mode has already printed that account's ledger rows, and under `--all-accounts` an earlier account's rows may already be written. Report a repeat on claude-config's GitHub Issues (linked from README.md).

### Machine identity

- Read your own current identity from read mode's `Machine` column, or from `--record`'s own confirmation line (`pr-cost: recorded PR #N / <identity>`).
- The identity file inherits "Data"'s never-hand-edit contract above: deleting `<config-dir>/machine-id` mints a new identity, under which every existing row reads as belonging to a different machine.
- Copying or symlinking `<config-dir>/machine-id` into a second account's config directory is the supported way to give two Claude accounts on one physical machine a single shared identity. This is the opposite case from "Refusals"'s sentinel-symlink warning under `--all-accounts` below, which exists because a *shared consent gate* defeats a per-account opt-in. A *shared identity* here is a legitimate operator choice, not a bypass of that warning's own rationale.

`<config-dir>/machine-id` shares its trust boundary with the ledger files themselves: anyone with write access to the config directory already has equivalent control over both. Symlink-adoption therefore grants no stronger integrity guarantee than this tool's other local file handling already assumes.

**Upgrading from an operator-chosen `--machine-label`.** A ledger may hold rows for one physical machine under two `machine` values: a hand-chosen `--machine-label` string and the newer generated identity. Captures are append-only, so both values persist (see "The re-record contract" and "Legacy rows" elsewhere in this doc). Two such rows for one PR in one account's ledger are two captures of one corpus. Keep only the latest and never sum them. Rows from two distinct physical machines are a different case and are summed (see "The grain" under "Redacted cross-account export" below).

**The as-of window.** A branch keeps accruing local transcript activity for a while after its PR merges, so capturing immediately after merge understates the PR's true cost. `--asof-window-days` (default `3`, per `_PR_COST_ASOF_WINDOW_DAYS_DEFAULT`) is the close-out window a PR must clear before it's eligible for capture. This default is a **provisional placeholder**, not a validated figure: the real close-out window is meant to be set as a measured percentile of (last priced turn − `mergedAt`) across the surviving corpus, and the default may change once that measurement lands. A PR recorded late still understates when its earlier sessions have aged out.

### The re-record contract

An unforced re-record of an already-captured `(host, repo, pr_number, machine)` refuses and names `--force`, unless the row meets the exception in the next paragraph. `--force` requires `--pr N`. The row it writes is for the PR that N's head branch resolves to, which on a shared head name can be a PR other than N (see "`--record`'s capture"). `--force` does not overwrite: it appends a new row carrying the same key, a fresh `captured_at`, and a `supersedes` reference to the prior row's own `captured_at`. Every prior row's existing values are left unchanged; a row predating a column gains it, filled from `_PR_COST_LEDGER_COLUMN_DEFAULTS`, when the file is next rewritten. A forced re-capture recomputes every transcript-derived figure from the transcripts that survive, so run it only while every session of that PR is still inside `cleanupPeriodDays`; a PR whose early sessions have aged out is understated, and the append is permanent. The tool does not check this: the guard below compares only the new `review_rounds` cell against the captured one, and nothing checks the scalar columns or `model_breakdown`. Judge it by when work on the branch began (its first session, which can come before its first commit), and skip the re-capture when in doubt. A second branch recorded later can also lower the scalar columns with every transcript present (see "Detached-`HEAD` attribution" in [`docs/transcript-analysis.md`](transcript-analysis.md)). A bare `--force` re-capture reads the repo scope. A row whose `capture_scope` is empty was recorded by a run whose flags the ledger did not keep: a bare run (the machine-wide scan then), `--this-repo`, or an explicit `--projects` glob. After a bare run, `--projects '*'` reproduces that scan and records `glob`. After any other run, repeat that run's flags, because `--projects '*'` can read more than the original did and the guard refuses only a loss. A row recorded with explicit scope flags needs the same flags again. Readers take the latest row per key (`_latest_pr_cost_row`, by `captured_at`). This is deliberate: vendor rate tables expire and the local corpus keeps growing, so more than one correction per PR is plausible, and this ledger is the sole surviving record once transcripts age out — a single-slot overwrite would lose everything before the most recent correction.

An unforced `--record` re-records a captured row whose `review_rounds` cell is below every comparable round `rule` (`COMPARABLE_ROUND_RULES` in `review_rounds.py`) when both of its conditions hold:
- this run reproduces the row's `session_count`, `turn_count` and five `*_tokens` values;
- the branch has no activity after the row's `captured_at`.

A re-record under this exception records the run's own `capture_scope`. An unforced `--projects '*'` run over a `repo` row below every comparable rule therefore appends a `glob` row carrying the same scalars. A bare unforced run over a row that reproduces its scalars and whose `capture_scope` is empty or `glob` appends a `repo` row.

A row the exception skips, or refuses because a cell of the new row failed, needs no command when the cause is transient: the next plain `--record` retries it. A skip caused by the scope change persists, because a bare run reads the repo scope. A legacy or `glob` row below every comparable rule whose machine-wide totals include sessions the repo scope does not read never reproduces its scalars under that scope, so every later plain run skips it again. Two commands clear it:
- An unforced `--record --pr N` run repeating the row's original scope, `--projects '*'` for a legacy row recorded by a bare run, when that scope still reproduces the row's scalars. The exception then appends a `glob` row. Without `--pr N`, the same run appends a `glob` row for every uncaptured joinable PR the glob reads, and for every other row that meets the exception. That run also sends GitHub the branch names of every project the glob matches (see "`--record`'s capture").
- `--force --pr N`, within the `cleanupPeriodDays` caveat above. With the same flags, as the already-captured line advises, it appends a `glob` row. A bare `--force --pr N` appends a `repo` row, and the guard passes it even when the row holds fewer rounds.

A skip also persists for a row below every comparable rule when the branch gained turns under "Detached-`HEAD` attribution" (in [`docs/transcript-analysis.md`](transcript-analysis.md)), because this run no longer reproduces the row's totals. `--record --force --pr N` re-records such a row, on two conditions:
- Its flags reproduce the row's original scope, as the first paragraph of this section gives them.
- It runs within the `cleanupPeriodDays` caveat above.

The guard runs no count check on it, because its rule is not comparable with the current one, so a run with a narrower scope can replace the row without a notice.

Forcing a row the exception leaves below every comparable rule is the aged-transcript judgment the `cleanupPeriodDays` caveat above warns about.

An unforced run that skips an already-captured PR, because the row does not meet the exception, prints this to stderr, where `<hint>` depends on the captured row's `capture_scope`:

```text
pr-cost:   PR #<a> for machine=<m> is already captured -- pass --force (with --pr) to append a correcting row<hint>
```

- `repo`: no hint.
- `glob`: `; a bare --force re-scopes the row to this repo, so pass the same --projects glob to keep its scope`.
- Empty: `; this row predates capture scope and was read machine-wide by default, a bare --force re-scopes it to this repo, and --projects '*' keeps the machine-wide reading`.

The `--force` help text gives `--projects '*'` for a row recorded before capture scope, without saying it reproduces the original scan only after a bare original run: "A row captured with --projects, or before capture scope was recorded, needs the same --projects (--projects '*' for the latter), or the new row is scoped to this repo." The row stores only the class, so repeating the glob is the operator's to remember (see "Capture scope, rounds absence and earliest activity").

`--record --force --pr N`, with the run's scope and account flags, also adds a `model_breakdown` to a PR captured before that column existed. The appended row carries the breakdown under the current `rate_stamp`, recomputes every transcript-derived figure from the transcripts that survive, and becomes the PR's current row. Under `--all-accounts` it does so in every account whose corpus touched the branch. The `cleanupPeriodDays` caveat above applies. A forced re-capture whose breakdown fails its check appends an empty-cell row that supersedes a populated one. The prior row remains in the ledger history, and the fix is to re-force, within the caveat above, after the cause is fixed.

Every `--force` re-capture, and every re-record under the exception above, per PR:
- runs a full scalar scan, plus the review-round scan for a branch with local transcript activity
- re-stamps `rate_stamp`
- moves a captured `review_rounds` cell to the current round `rule`
- adds one to the export's `correction_count`
- takes `join_confidence` and the size columns from the PR's current GitHub state, so a `high` row re-records as `medium` or `low`
- copies, never recomputes, `commit_count`, `review_comment_count`, `distinct_top_level_dirs`, `distinct_file_extensions`, `tests_changed`, `plan_file_added` and `risk_surface_flag` from the latest row with the same key when that row is `ok`, an empty cell as empty; over a degraded row it leaves them empty

A `--force` re-capture also refills a `review_rounds` cell that a failed pass or a failed check left empty, within the `cleanupPeriodDays` caveat above.

**The `--force` guard.** A `--force` re-capture is refused when the new `review_rounds` cell shows less than the captured one. The guard detects a lower `rule`, a lower count or summed `agents` under comparable `rule` values, or an empty cell over a captured one, and it waives the count check for a move into the repo scope. It does not verify retention and does not detect a loss masked by a gain in another round, so the "judge it by when work on the branch began" instruction above stays the operator's control. The prior row's cell is P and the new row's is N. The first matching case decides:
- P is not captured (empty): allowed, because that row holds no rounds.
- N is empty: refused, with the reason the absence gives. A P whose lists are all empty is a recorded zero, so it refuses here too.
- N's `rule` is lower than P's: refused.
- P's `capture_scope` is not `repo` (empty included) and N's is `repo`: allowed, whatever the counts.
  To keep a `glob` row's sessions, repeat its `--projects` glob.
  The guard cannot tell why N is smaller. The causes are:
  - P's rounds held another repository's sessions.
  - Transcripts aged out.
  - The repo scope does not read sessions P's wider scope did (a session started in a subdirectory of the main checkout, see "Capture scope, rounds absence and earliest activity").

  The new row's `earliest_surviving_activity_at` shows an aged-out loss only after the append.
- Comparable `rule` values (equal, or both in `COMPARABLE_ROUND_RULES`), where some skill in P has a longer list or a higher summed `agents` than in N, a missing skill key counting as empty: refused. Under comparable rules, these causes lower a skill's list length or summed `agents`:
  - A session transcript is gone: a skill's list gets shorter.
  - A dispatch transcript is gone: a skill's summed `agents` falls.
  - The re-run scope is narrower: both.
  - A second branch recorded later takes a `HEAD` round back from the row's branch: a skill's list gets shorter. This does not happen when the nearest named record on each side of the round, in the round's own directory, carries the row's branch.

  A later session that adds rounds raises the round count and lowers neither figure, so this check never refuses it.
- Otherwise allowed. A higher N `rule` that is not comparable with P's is allowed whatever its counts.

A `glob` re-capture over a `repo` row meets no scope check, so the cases above decide it. When they allow it, the appended `glob` row becomes the current row.

A refusal prints this to stderr, and the ledger stays unchanged:

```text
pr-cost:   PR #<a> for machine=<m>: refusing --force -- the new row would lose captured review rounds (<reason>); see docs/pr-cost.md
```

A single-account `--pr` run exits 1 at once. Under `--all-accounts`, that account skips the PR, and an account that records no row counts as skipped in the summary, as other skips do. The run then exits 1 after its summary and any count line.

A refused re-record under the exception, run without `--force`:
- prints `refusing to re-record (<reason>)` in place of the line above;
- takes one more `<reason>`, a failed per-model breakdown check;
- leaves the ledger unchanged;
- exits as the already-captured skip does: 1 for a single-account `--pr` run, otherwise 0.

The guard has no override. A re-capture over partly aged transcripts under a higher rule that is not comparable with the prior one passes, leaving the prior series only in the superseded row, and prints no notice.

Each `<reason>` has a next step, and none is a hand edit (see "Data"). The `--force --pr N` steps apply only under `--force`:
- `the review-round pass failed`: follow the remedy under "Write-time check failures". The captured row stays current, so repeat the same `--force --pr N` once the cause is fixed, inside `cleanupPeriodDays`.
- `the new cell failed its <rule> check`: the captured row stays current. For `build`, the reason ends with the exception's class name, as the per-PR line does, and never its message. Repeat the re-record once the cause is fixed. The "After an exit 1 for a `review_rounds` check failure" bullets under "Write-time check failures" say which rules are transcript-caused and which are defects to report.
- `this branch has no local transcript activity in this run's scope`: either the sessions aged out or ran on another machine, so a re-capture here would understate the scalars too and the captured row should stay, or this run's scope is narrower than the original capture's. For a row whose `capture_scope` is empty, `--projects '*'` reproduces the original scan only after a bare original run, and a row from any other run needs that run's flags repeated. For a row recorded with explicit scope flags, repeat them.
- `this checkout does not record review rounds`: update to a checkout that does.
- `this checkout's round rule is older than the captured row's`: update this checkout.
- `the new cell shows fewer rounds or agents for a skill under a comparable round rule`: keep the row unless this run's scope is narrower than the original capture's; then repeat its flags. For a row whose `capture_scope` is empty, `--projects '*'` reproduces the original scan only after a bare original run, and a row from any other run needs that run's flags repeated. Keep the row also when a second branch recorded later caused the drop, which can happen with every transcript present (see "Detached-`HEAD` attribution" in [`docs/transcript-analysis.md`](transcript-analysis.md)).

### Comparing rows across rate stamps

Two rows with different `rate_stamp` values were priced under different vendor rate tables. **Never compare their `usd` columns directly** — a change in `usd` between them can be a real cost difference, a pricing change, or both, and the columns alone can't distinguish which. The per-class token columns cover every priced model, so no single conversion table can be applied to them to normalize one stamp's dollars onto another stamp's rates. Two rows' dollars are comparable only in one of two cases:

- A check of the pricing code's git history shows their two stamps carried identical pricing.
- One stamp is addition-only relative to the other, and the earlier-stamped row's `unpriced_tokens` is 0.

Addition-only means that, across every commit carrying either stamp, each of these functions, which all exist in the earlier stamp's commit, gives the same result for every standard and fast label the earlier stamp priced:

- `_price_turn`: the same per-class dollars.
- `_context_at_turn`: the same prompt length.
- `_token_counts`: the same counts.
- `_cache_write_split`: the same split.

For `us_geo` and `fast_us_geo` labels the dollars match within float rounding, because the rate is multiplied before the tokens are priced, so a rounded micro-dollar can differ by 1. The model-independent multipliers keep their values.

An `unpriced_tokens` of 0 means every one of the earlier row's turns was priced at a rate the later stamp still shares. Adding a model's row leaves the stamp unchanged, so two rows under one stamp can differ by that model's dollars, and the earlier row's `unpriced_tokens` shows it. If the pricing code's git history shows no commit carrying a stamp, rows under that stamp are not comparable to any other row.

The comparison that never depends on the rate table is the token total: the sum of the per-class token columns plus `unpriced_tokens`. A row whose `unpriced_tokens` includes Fable-attributable tokens still fits this sum correctly, since those tokens land only in the scalar `unpriced_tokens` field, never split into the per-class columns.

A pooled total may sum dollars as recorded across differing `rate_stamp` values, carrying a label that states whether every contributing row meets the comparability rule above. The rule extends from a pair to a pool of any size by comparing every row against a single fixed reference, the most recent pricing state among them, rather than against each other pairwise. A dollar comparison across eras, groups, or any other split is made only when every row on every side of that split meets that rule. Which rows a total includes also depends on `join_confidence` (see "Totals over `low` rows" under "Join confidence"). Across the attribution cutover, the rule is necessary but not sufficient; see "Comparing dollars across the cutover" below.

### Comparing rows recorded with `--this-repo`

A `repo` row and a row with an empty `capture_scope` that a `--this-repo` run recorded are not comparable.

- **What differs:** a `repo` row reads the project directories of removed worktrees under `<main>/.claude/worktrees/`, as well as live worktrees. A row recorded before `capture_scope` existed by a `--this-repo` run read live worktrees only.
- **Affected columns:** every transcript-derived column, including `model_breakdown` and the `review_rounds` cell.
- **Unaffected columns:** the columns that came from GitHub, the key columns, `rate_stamp` and `captured_at`.
- **Telling a row's side:** a `repo` value marks the removed-worktree reach. An empty `capture_scope` alone does not mark a `--this-repo` row, because a bare run left it empty too and read every project (see "The re-record contract"). The difference is independent of the attribution cutover below, so judge each separately.
- **Pooled totals:** a pooled total mixing the two kinds of row carries a comparability label, as a total spanning the attribution cutover does.
- **Over-inclusion:** a `repo` row can include a same-named branch's sessions from another repo cloned under `<main>/.claude/worktrees/` (see the residuals under "Capture scope, rounds absence and earliest activity"). The PR-body block's `Transcript files scanned` cell, from `cost --summary`, also counts every transcript file of such a directory, whatever the branch or date.

### Pre-branch and subagent attribution

**What a row follows.** A row captured by a checkout that includes both blocks follows both the "Subagent attribution" and "Pre-branch default-branch attribution" blocks in [`docs/transcript-analysis.md`](transcript-analysis.md). The pre-branch rule counts same-session spend recorded on the default branch before the session enters the branch toward that branch. The subagent rule counts every subagent record toward the branch its dispatching main thread was on at that record's time, whatever repo the subagent worked in. In this section a *new-rule* row was captured by a checkout that includes both blocks, and an *old-rule* row by a checkout that does not.

**A figure can rise or fall.**
- Every transcript-derived column except `review_rounds` follows both rules: every `*_usd` and `*_tokens` column, `unpriced_turns`, `unpriced_tokens`, `invalid_usage_records`, `turn_count`, `session_count`, `sum_context_at_turn`, `mean_context_at_turn`, `opus_dollars`, `opus_dollar_share_pct` and `model_breakdown`. `review_rounds` follows the pre-branch rule and not the subagent one, per the bullet after this list. The `HEAD` rule that reaches every one of these columns is under "Detached-`HEAD` attribution cutover" below.
- The `gh`-sourced columns do not move: size, commit and review counts, the plan and risk flags, `distinct_top_level_dirs`, `distinct_file_extensions` and `tests_changed`.
- A PR body keeps the figures from its last sync.
- A body last synced from a checkout that does not include both blocks carries old-rule figures.
- Bodies carry no marker of which rule they used.
- The pre-branch rule raises the figure of the branch a session enters and lowers a `--branches main` figure. A PR that plans on the default branch before creating its branch is an example, such as a row with `plan_file_added` set.
- The subagent rule moves three cohorts:
  - A subagent record whose own tag differs from its dispatcher's branch, for example one still running after a switch, moves to the dispatcher's branch.
  - An untagged subagent record moves from unbranched to the dispatcher's branch.
  - A session with no branch-bearing main-thread record moves its subagent spend from the subagents' own tags to unbranched.
- The full `cost` report audits only the pre-branch rule's shift, in its `Pre-branch default-branch records credited` line. The subagent rule's shift has no audit line.
- `review_rounds` postdates both blocks, so no cell is old-rule in this cutover's sense. A round's branch follows the "Detached-`HEAD` attribution" block on each main-thread record and then the pre-branch block on the carried main-thread branch (the "Pre-branch default-branch attribution" block under `cost` in [`docs/transcript-analysis.md`](transcript-analysis.md) lists round attribution among the subcommands it covers). A dispatch prices into its round by `toolUseId`, so the subagent block does not apply. The cell's `rule` stamp marks later attribution changes.

**Cutover.** The boundary is a commit, reached per checkout at pull time, and no column records which rule a row used.
- Find the commit with `git log -S _attribute_pre_branch origin/<default-branch> -- claude/.claude/scripts/transcript_analysis/scope.py`. Empty output means the checkout predates the change. The boundary is the oldest commit printed. A row whose `captured_at` precedes the first commit that adds the name is old-rule on every machine, unless its capturing checkout already had it from a feature branch.
- A later row is old-rule on any machine whose checkout had not yet pulled that commit.
- An old-rule row is neither a lower nor an upper bound on its new-rule figure.
- An open PR's Cost section changes at its first sync after the pull.

**Detached-`HEAD` attribution cutover.** A row also follows the "Detached-`HEAD` attribution" block in [`docs/transcript-analysis.md`](transcript-analysis.md) when its checkout includes it.
- A `review_rounds` cell stamped `"rule": 3` marks such a row. A row with no cell carries no mark.
- A row stamped `"rule": 2` can only read low on additive columns, such as `review_rounds` and the `*_usd`, `*_tokens` and count columns. Its `mean_context_at_turn` and `opus_dollar_share_pct` ratios can move either way.
- "Comparing dollars across the cutover" below, and the comparability label it gives a pooled total, apply to this cutover too, with the cell's `rule` as the marker.
- `review-cost-by-size` and `routing-study` read rule-2 and rule-3 cells together.

**Comparing dollars across the cutover.**
- Rows are comparable across the attribution cutover only when all are new-rule, all are old-rule, or every old-rule row was re-captured from a pulled checkout. Meeting the rate-stamp rule does not establish this.
- Re-capture an old-rule row with `--record --force --pr N` and the flags that reproduce the original run's scope (see "The re-record contract"), inside `cleanupPeriodDays`, on the machine that captured it and from a checkout that has already pulled the commit.
- A re-capture from an unpulled checkout writes another old-rule row.
- A PR captured on several machines needs each machine's row re-captured.
- A new-rule row needs no re-capture.
- A re-capture moves the row to the current `rate_stamp`, so "Comparing rows across rate stamps" still applies to the comparison.
- Outside the `cleanupPeriodDays` window, exclude the row from cross-cutover dollar comparisons.
- A re-capture under the same `machine` value supersedes the old-rule row in the export, because the export keeps one row per (host, repo, PR, machine) by full-precision `captured_at`.
- Rows for one PR under different `machine` values meet Layer 1 of "Combining exports" below instead.
- A same-date tie in Layer 1 keeps the larger token total.
- When a re-capture's token total is lower than the old-rule row's, a re-capture under a different `machine` value can therefore lose to the old-rule row.

## Refusals

**Empty `--projects` (exit 2).** `pr-cost` refuses `--projects ''`, in read mode and under `--record`, before it reads a transcript or calls `gh`. Omit the flag for the repo scope, or pass `--projects '*'` to read every project directory on purpose. Except under `--record --pr N`, `'*'` also sends GitHub the branch names of every project (see "`--record`'s capture"). An empty glob would read every project directory and send those projects' branch names to GitHub.

**Multi-root (exit 2 without `--all-accounts`).** `pr-cost` refuses whenever more than one scan root resolves (e.g. more than one Claude account declared in `~/.claude/transcript-config-dirs`) — unlike a pure read command, this subcommand durably writes, and even its read mode could otherwise conflate two accounts' branch/repo data into one listing. Drop `--config-dir` to scope to a single profile, or pass `--all-accounts` to scan every declared account in one run instead.

**`--all-accounts`.** Lifts the multi-root refusal for both read mode and `--record`, looping the full report (local corpus scan, ledger read/print, and — under `--record` — ledger write) once per resolved account. `gh` auth and repo-identity resolution happen once for the whole run rather than once per account — they are account-independent (never scoped by `CLAUDE_CONFIG_DIR`). The PR lookup is per account rather than shared by the run, and "`--record`'s capture" says which branch names it sends.

Each account's own `pr_cost_recording` config key still individually gates whether *that account's* row is durably written: an account whose key resolves false or unset is skipped, not aborted, with a per-account stderr notice, and the run ends with a summary line stating how many of the declared accounts actually recorded a row. Symlinking one account's `claude-config.toml` (or its legacy `.pr-cost-enabled` file) to another's is not a shortcut — the existence/read check follows the symlink, so a symlinked file silently opts both accounts in together, defeating the per-account gate, and — because every key now lives in the same file — also merges every other config key between the two accounts; see [`docs/config-file.md`](config-file.md)'s "Per-account isolation" section. Create each account's `claude-config.toml` as its own regular file.

`PR_COST_LEDGER_PATH` forces one shared absolute ledger path; combined with `--all-accounts` across more than one resolved root, this would silently commingle every account's rows into a single file, defeating the per-account separation the config-key gate above depends on — refused outright (exit 2) instead. Drop `--all-accounts`, or unset `PR_COST_LEDGER_PATH` and let each account default to its own `$CLAUDE_CONFIG_DIR/pr-cost-ledger.tsv`.

**Residual cross-account correlation risk under `--all-accounts`.** `pr_number`, `machine`, the three round-count columns, and both timestamp columns (`merged_at`, `captured_at`) print raw, unredacted, in the read-mode listing — only `repo`/`head_branch` are redacted (see "Redaction" below). At single-account scope this was never a cross-account signal; under `--all-accounts`, two (or more) accounts' rows now print within one continuous invocation, so these columns become a real correlation surface between accounts. This is documented here, not newly redacted: the fields are genuine operator-facing data, and the risk is specific to genuinely multi-tenant declared accounts, not a single operator's own machine.

**`gh` identity mismatch (exit 2).** Before it sends any branch name, `pr-cost` resolves `gh`'s own effective target repo (`gh repo view --json nameWithOwner,url`) and compares it, case-folded, against this repo's own `git remote get-url origin` identity. A mismatch refuses rather than silently recording rows against the wrong repo — check `GH_REPO`, `gh repo set-default`, or an ambient cwd mismatch (the run may simply not be happening from this repo's own working tree). The confirmed identity is then pinned on every later `gh` call this run makes, so ambient `gh` state can't drift the target mid-run. The PR lookup names the identity's owner and repository, with the `origin` host as `--hostname`.

## Redaction: `head_branch` is opaque, `host`/`repo` are raw at rest

No redaction applies to what this tool sends to GitHub: read mode and `--record` send branch names unredacted to the `origin` host (see "Which branch names reach GitHub" under "`--record`'s capture").

`head_branch`:
- Never reaches the ledger file or a terminal in its original form — `_new_pr_cost_row` writes it through `_assign_root_scoped_redact_label` before it's placed in the row, and every print path (the per-PR progress line, the read-mode listing, the ledger preview, every refusal message above) does the same before display.
- The substitution is full-value and opaque (`account-<K>/branch-<N>`), not a scan for known-sensitive shapes — a branch name that happens to encode a client name in plain English (`feature/acme-onboarding`) has no gap to fall through, because the original string is never retained anywhere this subcommand writes or prints. There is deliberately no `--no-redact` escape hatch.
- This is a different mechanism from `deny-private-project-refs.sh`'s git-commit-time tracker-ID and blocklist scan — that hook covers the publish boundary for this repo's own source, not pr-cost's runtime output, and pr-cost never reads its `<config-dir>/private-projects.md` blocklist.

`host` and `repo` are not protected the same way at rest:
- `_new_pr_cost_row` stores both directly in the ledger row with no substitution, so every captured PR's host and owner/name pair sit in the ledger file in the clear, permanently, once written — an unmitigated gap.
- Terminal output is the one place `repo` *is* covered: the read-mode listing computes a redacted label via the same `_assign_root_scoped_redact_label` call `head_branch` uses before printing, so a `repo` value doesn't reach your terminal in the clear even though it reaches the file that way. `host` has no equivalent terminal exposure of its own — no print path in `pr-cost` itself displays it, redacted or otherwise. The redacted cross-account export below, however, does write a tokenized `host` into a durable file, unlike terminal output.
- For a GHE host specifically, this gap carries more identification risk than for `repo` alone — an internal GHE hostname is often the single most distinctive organization-identifying token in the row, the same reasoning `deny-private-project-refs` uses to treat internal-TLD hostnames as an always-on structural detector.
- Keeping the ledger file itself outside this repo's git tree does not close this — that only stops it from being published in a commit, not from sitting in the clear in a local file.

`model_breakdown` and `review_rounds` are stored in the clear too: they hold the PR's priced model IDs and its fast-mode, US-geo and long-prompt variant labels (see "The `model_breakdown` cell" and "The `review_rounds` cell" above), with no substitution.

## Redacted cross-account export

`transcript-analysis.py pr-cost-export --out PATH` reads every declared account's own `pr-cost-ledger.tsv`, collapses each to current state, redacts the five identity columns, truncates the three remaining timestamps to a date for a writer-form value, and writes the union to a single operator-named TSV — the reproducible input the cross-account, cross-repo analysis this ledger exists to support otherwise has no way to get. It makes no `gh` call and scans no transcript corpus of its own: it is a pure local file transform over ledger files already on disk. `--out` is required and there is no stdout fallback, since stdout inside a Claude Code session is captured into that session's own transcript — the exact leak this command exists to avoid. The destination must not already exist (refused, never overwritten). It must also sit outside any git working tree, reusing the same check `--record`'s own ledger-path refusal uses. See "Residual replication paths the git-tree check doesn't close" below for that check's own blind spots, which apply here too.

**Same per-account opt-in gate as `--all-accounts`.** An account is included only if its own `pr_cost_recording` config key resolves true (see "`--all-accounts`" above, and [`docs/config-file.md`](config-file.md) for the file and legacy-fallback mechanics). An account not opted in is skipped, not aborted, with a per-account stderr notice and a count in the provenance line's `skipped_not_opted_in`. This reuses the same `_config.config_enabled` call, so it inherits the same legacy-sentinel symlink caveat when `claude-config.toml` doesn't set the key: symlinking one account's `<config-dir>/.pr-cost-enabled` to another's silently opts both accounts into the export together, defeating the per-account gate. Create each account's sentinel (or `claude-config.toml`) as its own regular file.

**Parsing.** The file opens with a `#`-prefixed provenance line above the TSV header — pass `comment="#"` to a tab reader (`pandas.read_csv` handles this as-is), or `tail -n +2` before a raw split. `cut -f`, a bare `awk -F'\t'`, and spreadsheet imports all silently shift every column by one row if the preamble isn't stripped first.

- Do not strip lines or index columns by position. The last column, `capture_scope`, is empty on a row recorded before it existed, so a line can end in a tab (see the "Trailing cell" bullet under "The `review_rounds` cell").
- Read the provenance line's fields by their `key=` name, not by position, because a key can be inserted among them.
- Parse `review_rounds` with a TSV parser and a JSON parser, not a spreadsheet: a cell can reach 1048576 characters, and a spreadsheet can truncate it into invalid JSON.

**Columns.** `_PR_COST_EXPORT_COLUMNS` in `claude/.claude/scripts/transcript_analysis/pr_cost_export.py` is the ledger's own schema (see "Schema" above) with these changes:

- A leading `account` column (the full label, e.g. `account-1`, not the bare integer).
- `host`/`repo`/`pr_number`/`head_branch`/`machine` tokenized as `account-<K>/<kind>-<N>` (`head_branch` renamed `head_branch_label` — see below).
- `merged_at`/`captured_at`/`earliest_surviving_activity_at` truncated to a date. The truncation applies to a writer-form value: the parser holds `earliest_surviving_activity_at` to that form, while `merged_at` and `captured_at` accept any `fromisoformat` value, so a hand-edited one without a `T` exports whole. `rate_stamp` is already date-only and is carried through unchanged.
- `supersedes` replaced by an integer `correction_count`.

Every other column is byte-identical to the source ledger's own cell, except `model_breakdown` and `review_rounds`, which export in canonical encoding. A hand-reformatted source cell does not export byte-identical. The other exception is `review_rounds_absence`, which exports as `unrecognized` unless its value is empty or one of the writer's codes (`pr_cost._ROUNDS_ABSENCES`). `model_breakdown` is value-identical to the source cell. `review_rounds` passes the vocabulary filter below first, so it is value-identical only when the provenance line's `review_rounds_dropped_keys` is 0.

`model_breakdown` passes through un-tokenized, because a combiner needs a model key that stays stable across exports in order to re-price. The key carries nothing beyond the vendor catalogue: the rate table is committed to this public repo, and a PR's published `--summary` Cost block already names each priced model that PR used. Model, variant, and class keys are checked for shape only (see "Schema" above). The column stays DO-NOT-PUBLISH, because it rides an export row that carries the account dimension and because its variant labels record fast-mode and data-residency configuration. A long-prompt label also records that a model had turns over its prompt-length threshold. See the "The disclosed fields are not neutral" paragraph in `docs/transcript-analysis.md`'s `cost` section for why associating a PR with a model is non-neutral.

`review_rounds` passes through un-tokenized in canonical encoding, after a vocabulary filter. The filter keeps only vocabulary the exporting checkout knows, checked per key position:
- Skill keys against `review_rounds.REVIEW_SKILLS`.
- Round keys against the cell's count, token and flag field names (`_REVIEW_ROUND_COUNT_FIELDS`, `_REVIEW_ROUND_TOKEN_FIELDS`, `_REVIEW_ROUND_FLAG_FIELDS` in `pr_cost_ledger.py`).
- Model keys against the rate table.
- Variant keys against `_PRICING_VARIANTS`.
- Class keys against `_TOKEN_CLASSES`.

A name known at one position is unknown at every other. For what the export drops:
- Removed keys: every key not known at its position, so a model gone from the exporting checkout's rate table drops with a count.
- Emptied objects: a model or variant object that the removal empties is removed too, and a token object it empties stays `{}`.
- The count: one per key removed at the highest level that removes it, and nothing inside a removed key's value. It is a lower bound and says nothing about a dropped subtree's size.
- Where it is reported: the provenance line's `review_rounds_dropped_keys` sums the count over every exported row. When it is nonzero, the export prints this to stderr after its `wrote` line, with no key text:

```text
pr-cost-export: dropped <n> review_rounds key(s) this checkout does not know -- some rows lack fields, skills or models a newer checkout recorded, so their token splits can under-sum their dollars; re-export from an updated checkout before summing rounds (see docs/pr-cost.md)
```

The two JSON columns differ on purpose: `review_rounds` is vocabulary-filtered, and `model_breakdown` is shape-checked only. The filter scopes the un-tokenized claim for `review_rounds` to what the exporting checkout knows. `review_rounds` stays DO-NOT-PUBLISH, because it rides an export row that carries the account dimension.

**Account order and atomicity.** Accounts are visited in a fixed ordinal order, not the resolved roots' own order, so two exports of the same declared-roots file under different active profiles produce byte-identical row order. Every account's ledger is fully read and validated before `--out` is created, so a malformed ledger on any account aborts before any file is written and no partial export can exist.

**The grain: one row per `(host, repo, pr_number, machine)`, current state only.** All four key parts matter — a consumer grouping without `host_token` merges two distinct PRs sharing an `owner/repo` string across a GHE host and github.com. Summing one PR across two physical machines is correct, not a duplicate; that's why `machine` is part of the key rather than being collapsed away. Two `machine` values for one PR in one account's ledger are the exception (see "Upgrading from an operator-chosen `--machine-label`" above). `machine` itself is a tool-generated, opaque identifier (see "Machine identity" above), but it plays the same key role either way.

**`correction_count`** is the number of other rows sharing this row's key in the account's raw ledger, counted regardless of `status` (total captures minus one). `0` means this is the only capture ever recorded under that key. A corrected row is exactly as current and authoritative as an uncorrected one. A nonzero value is **not** on its own a trust or quality signal: the count conflates six unrelated causes with no reason code: rate-table refreshes, data-quality fixes, a re-capture that fills a cell an earlier capture left empty, a re-record after a review-round rule change, a re-capture that changes the `capture_scope`, and unexplained operator iteration.

**`head_branch_label` is not a join key.** The ledger's own `head_branch` cell already holds an opaque placeholder assigned during a *prior* `--record` run, under whatever ordinal scheme that run's own account/root ordering produced. This export re-tokenizes it rather than passing it through, because the stored label is stable only within the run that wrote it. The same repo in two different accounts always yields two unrelated tokens. A `pr` token is unique only within `(account)`, never globally.

**Residual correlation and the publication boundary.**
- Correlation surface: the `machine` token plus the three truncated dates are a light correlation handle across a corpus a third party might independently hold — the same residual `pr-cost`'s own `--all-accounts` read mode already documents above for the raw value, carried forward here via the token instead.
- Legacy rows: a row captured before the machine-identity change (see "Machine identity" above) persists in the ledger indefinitely once written, since captures are append-only. Its legacy `machine` value is tokenized on export like every other row's, but the provenance line's `legacy_machine_value_rows` count still flags it, since a hand-chosen label is a categorically different provenance from a tool-generated identity even once both are opaque tokens.
- Recapture does not retire it: a later recapture of the same PR under a new machine identity (`--record --force --pr N`) does not retire that earlier row — `machine` is part of `_collapse_pr_cost_rows_to_current`'s grouping key, so the recapture survives as its own separate row instead of superseding the legacy one. This count is a heuristic, not exhaustive: a legacy hand-chosen `--machine-label` that happens to match the hex shape (e.g. `deadbeef`) is not flagged, even though it is also a legacy, potentially operator-identifying value.
- No safe column subset to drop instead: the six-decimal `*_usd` floats and per-class token counts are higher-entropy per-PR fingerprints than the `gh`-sourced integers, so joinability against outside data is the mechanism, not any single column's entropy. The per-model mix and the variant mix add to that fingerprint, and the `fast` and `us_geo` variants record fast-mode and data-residency configuration facts, and a long-prompt variant exposes the summed tokens of every turn on that model whose prompt crossed its threshold, per PR in `model_breakdown`, with micro-dollars, and per round in `review_rounds`. The per-round series, its per-round variant labels and its `after_merge` flags add per-round resolution to the per-PR fingerprint and to the configuration facts the variants record.

Export rows are subject to CLAUDE.md's publication-boundary rule (see "Also redact structural fingerprints and provenance") — an export row, or any per-row figure derived from one, is not publishable. The one exception is an aggregate of PR counts, token counts, cost, and models used, reported in one bucket. Even that publishes only with the owner's per-figure yes under `docs/private-project-redaction.md` § "The owner can authorize one figure, case by case". That section also holds the composition check and the bars that stay in force alongside an authorization. A per-model or per-variant split of an aggregate is its own figure and is asked about separately, because associating a set of PRs with a model or variant is non-neutral. Sending the raw row-level file to anyone at all is a decision of the same class as publishing an aggregate: it must be made deliberately, not fall out as a side effect of an analysis session.

A figure derived from `review_rounds` (a round count, a per-round dollar or token value, an after-merge share) is outside the aggregate exception above, which covers only PR counts, token counts, cost, and models used in one bucket. Send such a figure to the owner privately. It publishes only in one of two cases:
- It is computed over "this repository's own corpus on a single account" (CLAUDE.md's wording), per `docs/private-project-redaction.md` § "Publishing a tooling measurement". Three kinds of figure do not meet it:
  - An export figure, because an export carries other repositories' rows.
  - A figure read from any ledger row, `review-cost-by-size`'s and `routing-study`'s included: a row whose `capture_scope` is not `repo` can hold another repository's session on a same-named branch, and a `repo` row carries the residuals in "Capture scope, rounds absence and earliest activity" above.
  - Read mode's per-skill round-count columns, which are `review_rounds`-derived figures under this rule. Read mode is not a publication instrument.
- The owner authorizes that specific figure under `docs/private-project-redaction.md` § "The owner can authorize one figure, case by case", with the bars listed there still applying.

**Rate stamps still apply.** See "Comparing rows across rate stamps" above for when two rows' dollars are comparable at all — this export's whole reason to exist is that comparison, and it governs here exactly as stated there. A pooled or combined total spanning the attribution cutover carries a comparability label too; see "Comparing dollars across the cutover" above, whose comparability bullet the rate-stamp rule alone does not satisfy. Likewise, `opus_dollar_share_pct` must be recomputed from a summed numerator and denominator across whatever rows are being aggregated, never row-averaged — the same caution `mean_context_at_turn` already carries elsewhere in this doc.

**Capture scope still applies.** A pooled total or cross-row comparison over export rows, from one export or several, states which `capture_scope` values it pools, an empty value included. See "Capture scope, rounds absence and earliest activity" above for what each value can hold.

A PR merged on the same day a cost-affecting change deployed needs manual resolution against the source account's own ledger, where `merged_at` still carries full precision — this export's truncated date alone can't disambiguate which side of the change the PR actually landed on. For an attribution-rule change such as the one in "Pre-branch and subagent attribution" above, the side of the change is set by the source ledger's `captured_at` against the capturing checkout's pull date, not by `merged_at`.

**Schema drift and the `corpus=` digest are independent checks.** Two exports are comparable only by column *name*, never by position or column count — that's what handles a schema change between two export runs. The provenance line's `corpus=` value is a short hash of each participating account's `(captured_at, machine)` identity pair. That pair comes from the account's ledger's first data row, which never changes or moves under append-only writes, so the pair is stable across export runs. Two exports share this digest only when they saw the same account set, which is what licenses comparing their `account-K` ordinals against each other. An account participates in this digest — and contributes an entry to `corpus_identities` — only if it's opted in *and* its ledger holds at least one row; an opted-in account with an empty ledger contributes nothing to either. It says nothing about schema. Like `_corpus_fingerprint` elsewhere in this tool, it is a same-corpus indicator, not a security boundary. The provenance line's `DO-NOT-PUBLISH` marker is stated inline rather than reusing this tool's existing `DO NOT PUBLISH` banner text, because nothing enforces it at runtime the way that banner's own gate does.

**`corpus_override=1` flags a root set built without this workstation's real declared-roots file.** It's set by `_config_dir.py`'s `declared_roots_file_is_overridden()` — see that function's own docstring for exactly which env vars and conditions trigger it. This includes both a synthetic test fixture and a genuine real single-account run with no cross-account declaration (`CLAUDE_CONFIG_DIR` set, `~/.claude/transcript-config-dirs` absent) — treat both as unverified provenance, not necessarily fabricated data. See `docs/transcript-analysis.md`'s "Testing against a synthetic corpus" section for the recipe and why it's the safe way to smoke-test this or any other subcommand. Unlike the real-export sign-off exception (see the aggregate exception above), an export carrying `corpus_override=1` must never be published in any form, even in that same aggregate shape — its provenance is unverified, so no aggregate derived from it can honestly represent confirmed real spend.

**Filter the commit, review and file columns by value as well as by `status`.** An `ok` row can lack `commit_count`, `review_comment_count` and the five proxy columns (see "Schema"), and a `status != "ok"` row carries zeros in them. An empty cell means unknown, not zero or false. So a statistic over these columns leaves out empty cells and degraded rows, and says how many PRs it left out and that the values it keeps can be wrong (see "Schema"). The rows that hold values are not a random sample of PRs, because holding them depends on when the PR was first recorded. `additions`, `deletions` and `changed_files` come from the PR lookup and need no such filter. Under this export's grain, however, a key whose *latest* capture is degraded contributes no row at all to such a statistic, not merely an excluded one. An earlier complete capture, if one exists, is recoverable only from the source account's own ledger. The export's collapse step always takes the latest capture by `captured_at` and never prefers an older `ok` row, since inverting an operator's own explicit correction would be worse.

**The legacy-header `host` backfill carries through unchanged.** A ledger row parsed under the pre-host-column header (see "Schema" above) has its `host` backfilled to `github.com` before this export ever sees it — a validated historical fact (every such row predates GHE support), not a guess, so it tokenizes identically to a row that recorded `github.com` explicitly rather than reading as lower-confidence. The provenance line's `legacy_header_accounts` counts pre-host-header ledgers only; a ledger under the pre-`model_breakdown` header does not count.

**Re-running.** `--out` never overwrites, so each run needs a fresh, distinctly-named path (a timestamped filename is a reasonable convention). A `--out` on a non-POSIX mount (SMB/CIFS without ACL mapping, exFAT) can silently ignore the file's `0600` creation mode; this is accepted, not re-checked at runtime. Finally: inspecting the resulting file inside a Claude Code session — reading it with the `Read` tool, or `cat`-ing it in a `Bash` call — copies its rows into that session's own transcript, the identical leak this command's own `--out`-required, no-stdout design exists to close. Inspect it in a separate terminal instead.

### Combining exports

Concatenating two or more `pr-cost-export` outputs directly double-counts: the same corpus can appear in more than one export, the same real PR can appear in more than one row, and an export's own tokens are unique only within the run that produced them (see "`head_branch_label` is not a join key" above). Combining them into one cross-account aggregate needs a validation pass, a namespacing step, and a two-layer clustering pass, in that order. Combine one export per physical machine, and only when no account's ledger is synced between machines. The `corpus=` check below catches only two inputs with identical account sets. An account present in two inputs whose account sets otherwise differ passes that check and is double-counted.

**Validate every input before reading its rows.** Accept an input only when line 1 is the export's `# pr-cost-export` provenance line, carrying the `DO-NOT-PUBLISH` marker and `corpus_override=0`. Run this check on the raw file, before stripping that line for parsing (see "Parsing" above). Each condition below is either a refusal of the whole input or a skip of one row:

- Refuse the input when its provenance line is missing, misplaced, or unparseable, because the duplicate-corpus check below has no `corpus=` digest without it.
- Refuse the input when it carries `corpus_override=1`, because its provenance is unverified, so it cannot be combined with anything (see "`corpus_override=1` flags a root set..." above).
- Refuse every input that shares a `corpus=` digest with another input, keeping none of them, because the same corpus was fed in twice, which would double every figure it contributes.
- Refuse every input that is byte-identical to another input, keeping none of them, for the same reason: the same corpus was fed in twice.
- Refuse the input when it is missing a column the procedure needs. Read every column by its header name, rather than assuming column position or count. `model_breakdown`, `review_rounds`, `review_rounds_absence`, `earliest_surviving_activity_at` and `capture_scope` are never required columns: an export lacking `model_breakdown` or `review_rounds` means every row is not recorded, and one lacking the other three means every row predates them.
- Skip the row, and count it in a diagnostics tally, when a numeric column (a token or dollar count) fails to parse as a number.
- Skip the row, and count it in the same diagnostics tally, when `captured_at` or `merged_at` fails to parse as a date.

A row skipped under the two bullets above is not grounds to refuse the whole input: one malformed row elsewhere in a large export shouldn't discard every other row's data.

Leave an input out of round sums when its provenance line's `review_rounds_dropped_keys` is nonzero, or re-export it from an updated checkout first, because its token splits can under-sum its dollars (see "Columns" above).

A session older than `cleanupPeriodDays` at capture time makes a PR's round sum an undercount on the retention axis, unless the branch-records archive held it and the capturing pass's scope read it. This holds even when every round list is empty. A row's `earliest_surviving_activity_at` is the one field that bears on it (see "Capture scope, rounds absence and earliest activity").

**Namespace every token by its source input.** Prefix every `account`, `host`, `repo`, `pr_number`, and `machine` token with a label naming the input file it came from, before comparing anything across inputs. A token is unique only within the export run that produced it, so once two exports are combined, a PR's true identity is the tuple of its input, account, host, repo, and PR number. The plain (account, host, repo, PR number) tuple is not enough, because two separately-run exports can each reuse the same tokens for different PRs.

**Cluster namespaced rows into real PRs in two layers.** The first layer resolves recaptures within one input and account.

Layer 1: rows that share host, repo, and PR-number tokens are two captures of the same corpus (see "Upgrading from an operator-chosen `--machine-label`" above). Keep the row with the later `captured_at` date. On a same-date tie, keep the row with the larger token total and count the tie as ambiguous.

Layer 2 resolves the same real PR appearing under different accounts or different input files. Take two first-layer rows from different input/account groups. If both carry `ok` status and agree on every field of this fingerprint, treat them as one real PR:

- merged date
- `additions`
- `deletions`
- `changed_files`
- `commit_count`
- `distinct_top_level_dirs`
- `distinct_file_extensions`
- `tests_changed`

The last four fields are empty on a row that never collected them:

- Rows that hold all four are compared with each other on all eight fields.
- A row that leaves the four empty is compared on the first four. It joins the other `ok` rows that share those values only when those that hold the last four agree on them and no input/account group holds two of the rows, this one included. Otherwise it is a collision and stays unmerged.
- Matching on four fields makes both a false merge and a missed duplicate more likely.

Three kinds of column or row stay out of the fingerprint:

- `review_comment_count`, because reviews can still arrive after merge.
- `plan_file_added` and `risk_surface_flag`, because both depended on the globs of the run that wrote the row, which can differ between captures.
- A degraded row (`status` other than `ok`), which never matches this way because its zeroed commit, review and file columns would otherwise collide with any other degraded row's zeros.

A total or share over one of the seven commit, review and file columns takes one value per matched PR and column, from that PR's latest `ok` row, by `captured_at`, that holds one. A row that Layer 1 dropped can supply it, and Layer 1's tie rule settles a same-date tie. State how many PRs had a value and how many had none.

Count a matched PR once, and sum its dollar and token columns across every matching row. A fingerprint shared by more than one row within a single group is a collision, and every row carrying it is excluded from merging rather than guessed at. A fingerprint merges across groups when every group holding it holds it exactly once. When that holds, every row carrying it unions into one PR, however many groups are involved. The fingerprint is not unique, so the layer-1+2 PR count is an estimate that can be off in either direction: a false cross-group merge lowers it, an unmatched duplicate raises it. It never exceeds the layer-1 count.

Per-skill round counts and the as-priced `main_usd_micros` and `agent_usd_micros` totals add across matched rows only when those rows hold comparable `rule` values (one value, or 2 and 3), subject also to Layer 1's keep-latest rule and the rate-stamp rule. A pool spanning two `rule` values that are not comparable is summed per value or left out. Only the ordered series needs a single row, because rounds carry no timestamps to interleave, and `after_merge` stays per row.

Whether the combined rows' dollars — including the numerator and denominator behind the Opus-family share of dollars — are comparable across differing `rate_stamp` values follows "Comparing rows across rate stamps" above. A total or ratio of any transcript-derived figure also follows "Totals over `low` rows" under "Join confidence", applied before Layer 1. Any pooled figure, not only a dollar total, also follows "Capture scope still applies." above. A total spanning the attribution cutover also needs the comparability bullet under "Comparing dollars across the cutover" above. What may be done with the combined result once computed follows the same rule as any other export figure: see "Export rows are subject to CLAUDE.md's publication-boundary rule..." above. Every input copy on the combining machine, and every file the procedure writes, gets the export's own handling. That covers combined row-level data, the diagnostics tally, per-input subtotals, and any split output. Each such file sits outside any git working tree and any cloud-sync folder, sits in an owner-only directory, opens with a `DO-NOT-PUBLISH` provenance line, and is never read inside a Claude Code session. No `--out` check applies to any of these files. The procedure writes its own outputs directly, and the owner copies each input in by hand. The procedure's stdout and stderr go to a file the session never reads, so only a single pooled summary reaches the session. Before relying on or proposing a pooled figure, the owner checks the diagnostics skip tally outside the session, and a nonzero skip count means the figure can be off in either direction.

## Residual replication paths the git-tree check doesn't close

`--record` refuses (exit 2) when the resolved ledger path sits inside a git working tree, so the default location is never accidentally committed. That check walks up from the ledger path to the nearest existing ancestor and asks git directly whether it's tracked — it cannot see two git-invisible ways the same branch/repo data could still end up shared or duplicated outside this machine:

- **A cloud-sync folder** (Dropbox, iCloud, OneDrive, or similar) syncing `$CLAUDE_CONFIG_DIR` or `PR_COST_LEDGER_PATH`'s directory. The ledger's at-rest data (see "Data") — more sensitive than the weekly ledger's aggregate-only rows — would replicate to every device and account the sync folder reaches. `<config-dir>/machine-id` is exposed to this same sync half too, since it lives alongside the ledger. A sync folder covering only `PR_COST_LEDGER_PATH`'s own directory does not expose `machine-id`, since the identity file is deliberately never resolved through that override (see "Machine identity" above). Unlike the ledgers' own residual, which is disclosure of content already at rest, a replicated `machine-id` has a distinct, more active consequence. Two physical machines silently resolve to one generated identity, which the shipped ledger and export code both key on directly. Concretely:
  - `pr-cost-export`'s row-collapse step silently drops one machine's row as though it were the other's stale self-correction.
  - `cost-ledger --record`'s weekly upsert refuses with a `ValueError` that gives no hint the cause is a cross-machine collision.
  - `pr-cost --record` treats a second machine's capture as already-captured and skips it without `--force`.
- **A bare-repo dotfile manager** (yadm-style, tracking `$HOME` via `--git-dir`/`--work-tree` flags rather than an in-tree `.git`). The git-tree check looks for a conventional in-tree `.git`; a bare-repo dotfile manager's tracking is invisible to it, so the ledger could be silently version-controlled and pushed to a remote without the check ever firing. `<config-dir>/machine-id` is exposed the same way, since `$CLAUDE_CONFIG_DIR` is `$HOME`-rooted by default.

Avoid both if the ledger's contents should stay off a shared destination — this is independent of, and in addition to, `repo`'s and `host`'s own raw-at-rest exposure above.
