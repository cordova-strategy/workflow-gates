# transcript-analysis.py reference: reviewers

These subcommands measure reviewer dispatches and their results: what reviewers report and whether it is acted on, how their file reads come back, and whether an authoring agent's diff drew a must-fix finding.

[`transcript-analysis.md`](transcript-analysis.md) holds the index of which file has each subcommand, and the shared rules, which include scope and publication safety.

## reviewer-yield

**Purpose.** Per-reviewer-agent-type dispatch-to-verdict yield: for each main-thread or `review-orchestrator`-run reviewer-agent dispatch (`staff-*`, `ciso-reviewer`, `comment-discipline-reviewer`, `skill-fidelity-reviewer`), joins it to its own subagent transcript via `subagents/<id>.meta.json`'s `toolUseId` field, then classifies the transcript's last assistant text (a text block, or a `SubagentHandback` tool call's message) as findings-found, zero-finding, or unclassified — answering "are reviewer-agent dispatches producing real findings, or mostly zero-finding passes" (the efficiency-audit tracking issue's F4). A second table reports, per (agent type, verdict bucket), whether the paths a reviewer cited were later edited — answering "did the session subsequently act on what was cited," not only whether the reviewer spoke (GH-558). A reviewer that a main-thread `review-orchestrator` dispatch runs is counted, read from the orchestrator's own transcript. A reviewer nested under any other subagent type is not counted. This subcommand is not a publication instrument: see `docs/private-project-redaction.md` § "Publishing a tooling measurement" before quoting any figure it prints.

**Flags.**
- `--projects GLOB` — project directory glob (default: `*`)
- `--this-repo` — scope to this repo's worktree project dirs, instead of a machine-wide glob (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`")
- `--since Nd` — limit to dispatches with timestamp in the last N days (e.g. `30d`)
- `--until DATE` — inclusive end date (`YYYY-MM-DD`), absolute rather than relative. Bounds dispatch detection (table 1) only. Table 2, the cited-path edit-overlap table, is not date-windowed — its paired tool-result/edit indexes are `since_ts`-only (see the second table's columns below). Combinable with `--since Nd`. Both bounds apply independently.
- `--redact` — print each untracked agent type as `agent-type-<N>` in both tables, at any root count.
  - A tracked type is one named by a git-tracked `agents/*.md` stem in the checkout that runs the script (this toolkit's own `agents/` directory, not the project under analysis), or by the built-in `general-purpose`, `claude-code-guide` or `Plan`. A tracked type prints as its own name. When `git` fails, only the built-ins count as tracked, so every other type relabels (see `docs/transcript-analysis-activity.md` § "subagent-mix" for the other cause of this built-ins-alone fallback).
  - `N` counts from 1 over the sorted distinct untracked names alone.
  - Labels are stable within one run, not across runs, since the run's window and scope decide which untracked names it numbers.
  - Rows stay ordered by the raw agent-type name, so a relabelled row's position among the other rows follows where its raw name sorts.
  - Without `--redact` both tables print every agent type by its own name, with ASCII control characters removed.
  - Cited-path candidates are held only as sha256 digests and never surface as raw paths.
  - This does not cover the pre-existing `--projects` scope-header line (shared by every subcommand — see `docs/private-project-redaction.md` § "Publishing a tooling measurement").

**Sample output** (synthetic, illustrative counts only).
```
## Reviewer-agent yield (last 30d)

AgentType                    Dispatches  Orch   Found   Zero  Unclass  Findings
-------------------------------------------------------------------------------
ciso-reviewer                       357   139     205     64       88       389
staff-sdet                          142    61      73     29       40       131

  (review-orchestrator dispatches: 41 read, 2 had no readable transcript; 3 reviewer dispatches on a read transcript had no sidecar and are not counted)

## Reviewer-agent cited-path edit overlap (last 30d)

AgentType                    Bucket          Dispatches  Cited Active Edited         Rate
-----------------------------------------------------------------------------------------
ciso-reviewer                findings-found         205    168    152     71        46.7%
ciso-reviewer                zero-finding            64     49     44     13        29.5%
ciso-reviewer                unclassified            88 excluded excluded excluded     excluded
staff-sdet                   findings-found          73     58     54     19        35.2%
staff-sdet                   zero-finding            29     15     13      4        30.8%
staff-sdet                   unclassified            40 excluded excluded excluded     excluded

  (Active/Edited count edits inside subagent transcripts too. A reviewer agent's own writes are excluded.)
  (Rates pool main-thread and review-orchestrator dispatches. Active from review-orchestrator dispatches: findings-found 118 of 206, zero-finding 31 of 57.)
```

**When to reach for it.** Judge whether a reviewer agent's dispatch volume is worth its cost. Verdict classification is best-effort: it recognizes the `**No X concerns**`, `Wrote findings to <path>. Found <N> issues.`, `**Approve with concerns**`, and `**Request changes**` contract shapes (case-insensitive, bold-optional, singular/plural-tolerant) documented in `claude/.claude/agents/*.md`. The bulleted `**Approve with concerns**`/`**Request changes**` verdicts land in `Found` alongside the numeric-count verdicts, but carry no derivable count of their own — `Findings` is therefore a lower bound on actual findings, not an exact total. A dispatch whose `subagents/*.meta.json` sidecar can't be resolved at all is excluded entirely, not counted as `Unclass`. A `subagents/*.meta.json` sidecar that exists but is unreadable (invalid JSON) or is missing `toolUseId` is a second, distinct exclusion path — also excluded entirely, and corpus-wide counted in a `(N meta.json files failed to parse, excluded)` line printed under the table.

The `(review-orchestrator dispatches: ...)` coverage line prints under the first table only when one of its three counts is non-zero. The `read` count is the `review-orchestrator` dispatches whose own transcript was read. The `had no readable transcript` count is those with none. The `reviewer dispatches on a read transcript had no sidecar` count is nested reviewers the join could not resolve, which are not scored. Each count is of distinct ids per session. A spawn with no usable `id` is the exception and counts once per block in the `had no readable transcript` count.
- A non-zero `had no readable transcript` or `had no sidecar` count can include a dispatch that never ran, as `author-outcome`'s "Unreadable transcripts" bullet says of its own count, so neither shows a failed join by itself.
- A failed join on the `.meta.json` of a reviewer that a `review-orchestrator` dispatch ran, because it has no usable `toolUseId`, also raises the `meta.json files failed to parse` count. That reviewer also counts in the `had no sidecar` count.
- A round that straddles a window edge can score nested dispatches whose spawn falls outside the window. For the same reason the `had no sidecar` count can be non-zero with the `read` count zero, as in `0 read, 0 had no readable transcript; 1 reviewer dispatches on a read transcript had no sidecar`.
- An unreadable orchestrator transcript whose spawn precedes the window is counted nowhere, and its in-window nested reviewers are lost, so the line undercounts at the window's leading edge.
- A malformed main-thread record that carries a `review-orchestrator` spawn block, such as one with a non-string text block, is dropped and counted nowhere in this command. Its nested reviewers are not scored. `reviewer-reads` repairs the same record and reads its round, so `reviewer-yield`'s `Orch` figures and coverage line can differ from `reviewer-reads`' `dispatches=` counts and its three orchestrator pass-line fields (`reviewer-reads` prints no `Orch`).

The second table's columns: `Cited` = dispatches yielding at least one extracted, path-normalized citation (excluding the dispatch's own findings-file target and any cited plan file, which would otherwise self-match a `/plan-review` dispatch against the plan the parent then edits). `Active` = of those, dispatches after which the session recorded any code edit at all — a null control for "was the session still working," not yet path-specific. `Edited` = of the `Active` ones, a *cited* path itself was among the edited paths — the real cited-path-overlap signal. `Rate` = `Edited ÷ Active`, so it cannot exceed 100%. `insufficient` in `Rate` means `Active` fell below 10 for that cell — too few qualifying dispatches to report a rate. `excluded` marks the `unclassified` bucket, which this table doesn't score at all. **`Active`/`Edited` count edits inside subagent transcripts too**, not just parent-main-thread ones. The run re-reads files the corpus-wide merge already read: reviewer transcripts, to build the reviewer-write exclusion, and `review-orchestrator` transcripts, to find the nested population. The `review-orchestrator` read is bounded only above, by `--until`, so its cost scales with the retained orchestrator history and not with the window. A reviewer agent's own writes are excluded from the edit index, so routine review bookkeeping can't inflate `Active` (see `cmd_reviewer_yield`'s docstring for exactly which writes that covers). **`--until` never bounds this table's cited, active and edited counts.** `compute_reviewer_yield_data`'s paired tool-result and edit indexes are built `since_ts`-only. A run with `--until` set prints a caveat line under this table's heading rather than silently applying a bound it can't honor.

The first table's `Orch` counts, of each row's dispatches, the ones a main-thread `review-orchestrator` dispatch ran, so unclassified and uncited nested dispatches count too. Rows and rates pool both paths, and `Active` and `Edited` are measured from each dispatch's paired tool result on both. The footer under the second table prints only when some `Orch` count is non-zero. It gives, per bucket, the `Active` dispatches that a `review-orchestrator` dispatch ran against all `Active` ones, summed across agent types. A background-run reviewer's paired result can be its launch acknowledgement (observed on one harness version, not measured), so an edit made while that reviewer still runs can count as after it, for nested and main-thread dispatches alike.

---

## reviewer-reads

**Purpose.** How reviewer subagents' whole-file `Read` calls came back (complete, partial or refused), whether the reviewer read on afterwards, what share of reviewer spend went to `Read`, the review ledger's terminal dispositions, and the harness versions and models behind the reviewer windows. Run over a window before and a window after a change to how reviewers read files, with the same window length, account and checkout, it shows what the change did to those figures. It is a measurement of tool results, not of whether a review was good.

**Flags.**
- `--this-repo` -- required. The command exits 2 without it and refuses any `--projects` scope.
- `--since DATE` and `--until DATE` -- both required, zero-padded `YYYY-MM-DD` UTC dates. The window runs from `--since` at 00:00:00Z up to, not including, 00:00:00Z on the day after `--until`, so `--since` equal to `--until` is one day. The command exits 2 before any scan for a missing date, for an unpadded date such as `2026-1-5`, and for a `--since` after `--until`. There is no relative `--since Nd` form, because a relative window cannot be re-run to the same figures. The usage line shows both flags as optional, and each flag's help says "Required", because the command checks them itself and exits 2 under its own label.

The command refuses a top-level `--config-dir` (exit 2). It has no `--config-dir` flag of its own and does not consult `~/.claude/transcript-config-dirs`, a file that sits in the home directory whichever account is active. It reads the active config dir's `projects/` directory (`$CLAUDE_CONFIG_DIR` when set, else the default config dir) and its `review-narrative-ledger/` directory.

**Scope.** `git worktree list` is called once. Its paths feed the transcript scope, as project-directory slugs, and the ledger-file scope, as hashed file names. The transcript scope admits what `--this-repo` admits (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`"), including the project directories of removed worktrees. The ledger scope opens only files named for a listed path, so a removed worktree under `<main>/.claude/worktrees/` has its sessions scanned while its ledger file, if it still exists, is not opened. A removed worktree outside that directory is read by neither half. The reviewer-yield section reads a second, subagent-inclusive iterator over the same one root.

**Populations.**
- *Reviewer windows* are subagent transcripts whose sibling `.meta.json` `agentType` is a reviewer type (a `staff-` name, `ciso-reviewer`, `comment-discipline-reviewer` or `skill-fidelity-reviewer`) and whose first timestamped record falls inside the window. A record whose timestamp is missing or unparsable is not timestamped.
  - `skill-fidelity-reviewer` windows are left out and counted, because that agent's instructions carry no read-every-changed-file rule.
  - Reviewer windows that have no timestamped record are counted and left out.
  - A reviewer dispatched by another subagent is included, because the command reads every `.jsonl` file in a session's `subagents/` directory and `corpus._index_subagent_dispatches` records that the harness writes nested dispatches there too. That harness behaviour is unverified against the harness's own documentation.
  - Plan-review and code-review dispatches of one reviewer type are not told apart, because `.meta.json` names no dispatching skill.
- *Main-thread round Reads* are main-thread `Read` calls whose `tool_use` block lies inside a review-round window (`code-review`, `plan-review` or `ready-for-review`) whose opening record falls inside the window. A call one of this repository's gates denied opens no window, as under `review-round-cost` (see `docs/transcript-analysis-review-rounds.md` § "review-round-cost", "Round detection caveats"). Main-thread records are deduplicated by request id first, so a call split across duplicate records counts once. The round-window join counts a repeat of a call only within one window. A call that recurs from an earlier window or file counts in `whole_file` but in no outcome, so the outcomes plus diff-handoff can fall short of `whole_file`.

**What each printed count covers.** The `window:` line bounds only the counts that say so.
- `sessions` and the scan-gap counts on the `skipped input:` line cover every retained in-scope transcript, whatever the window. `reviewer_windows` is windowed. `invalid_usage_turns` counts every main-thread turn and only the reviewer windows in the window.
- `reviewer windows with no timestamped record` is not windowed, because such a window has no timestamp to test. It includes `skill-fidelity-reviewer` windows. `skill-fidelity-reviewer windows left out` counts only those whose first timestamp is in the window.
- The headline, its estimate-band count, its outside-the-denominator counts and the by-reviewer-type counts cover reviewed files only, apart from `windows`, which counts every reviewer window. The outcome tables and every diagnostics line cover all three roles, diff handoffs included.
- `other_error` therefore prints twice, under two labels: "outside the denominator, reviewed files only" in the headline and "all roles" in the diagnostics. The two differ by the diff-handoff errors.
- In the ledger section, `id_less_disposition_rows` and `unknown_disposition_rows` are windowed. The `left_out_*` counts cover every row of every date and disposition in the files read, `CLEAN`, `CONSULT`, `STOP` and carry rows included.

**File roles.** A *diff handoff* is a file whose parent directory is named exactly `code-review-diff-markers` or `cumulative-review-diff-markers`, the two directories the review-diff script writes into. Every other file is a *reviewed file*, split by `read-cost`'s file kind into `code/other` and *prose*. Prose is the `instruction` and `other_prose` kinds together. `instruction` is decided by path, whatever the extension, so prose also holds code and JSON files under `skills/`. The headline and the outcome-by-size tables for reviewed files count reviewed files only, and diff handoffs print as their own rows.

**Outcome of a whole-file call.** A whole-file call has no `offset` and no `limit`, the predicate `read-cost` applies. The predicate applies to failed calls as to successful ones. The outcome comes from the structured `toolUseResult.file` record the harness writes beside the result, never from the result text. Each call takes the first class below that fits:

1. `refused_over_limit`: a failed call whose error text holds `exceeds maximum allowed`, the phrase both known size-refusal wordings share. The match is case-sensitive.
2. `other_error`: any other failed call. One whose text holds `File content (`, or `exceed`, `maximum` or `too large` in any case, also counts as `unrecognised_limit_error`, which means the harness used a refusal wording the command does not know.
3. `size_unknown`: a success whose structured fields failed a check. It prints by reason: `multi_result_record` (one record holding several results), `tool_use_result_not_a_dict`, `file_not_a_dict`, `file_path_mismatch`, `line_field_invalid` and `truncation_flag_invalid`.
4. `partial_token_cap`: `truncatedByTokenCap` is true, whatever `startLine`, `numLines` and `allow_large` say.
5. `size_unknown` under `start_after_first_line`: `startLine` above 1.
6. `size_unknown` under `lines_exceed_total`: `numLines` above `totalLines`.
7. `complete_allow_large`: `numLines` equals `totalLines` and the call passed `allow_large: true`.
8. `complete`: `numLines` equals `totalLines`. An empty file, with both counts 0 and `startLine` 0 or 1, is complete.
9. `partial_unflagged`: `numLines` is below `totalLines` and the flag is absent. The Read tool's documented 2,000-line default limit explains it on a longer file. On a file of 2,000 lines or fewer it counts as an unexplained partial, and whether any harness version leaves the flag unset when it cuts by tokens is unverified.

**Targeted calls** carry an `offset` or a `limit`. A refused one included, they take no outcome class. Where they appear:
- They enter no outcome table, no headline count and no follow-up population.
- In reviewer windows, a targeted call appears in the call counts only as a later `Read` under follow-up and coverage.
- A refused `limit`-only call therefore leaves no trace in the call counts.
- A `read_truncation_notice` record can name a targeted call, such as one with `offset` 1 and no `limit`. The notice-agreement diagnostics count that as naming another call.
- A successful targeted call adds its weight to the Read share.
- A successful targeted call's `totalLines` can set the size bucket of a whole-file call on the same path in the same window that has none of its own.
- Main-thread round Reads count targeted calls beside whole-file calls.

**Size bucket**, by the file's `totalLines`: up to 1,000 (an empty file included), 1,001 to 2,000, over 2,000, and unknown. A call without its own `totalLines`, a failed call included, takes the largest one any `Read` in the same window saw for its path.

**Headline.** *Partial* is `partial_token_cap` or `partial_unflagged`. *Refused* is `refused_over_limit`. They print apart, and a refused read is never called partial.

A whole-file call of a reviewed file is *larger than one Read call* when any of these holds:
- it is partial or refused;
- it is `complete` or `complete_allow_large` on a file over 2,000 lines;
- it is `complete_allow_large` with an estimated 25,000 tokens or more (4 characters per token).

A plain `complete` call came back whole from one default call, so its estimate never moves it into the denominator.

The headline is partial calls, refused calls and their sum, each over the larger-than-one-call calls, for `code/other`, for prose and pooled. Beside it prints the count of `complete_allow_large` calls on files of 2,000 lines or fewer whose estimate falls from 20,000 to 29,999 tokens, where the estimate alone decides the denominator. `other_error` and `size_unknown` calls stay out of the denominator, and their counts print beside it.

**Follow-up and coverage.** For each partial or refused whole-file call in a reviewer window, where a call's place in its window is the position of the first `tool_use` block carrying its id:
- `later_offset_read`: a later `Read` of the same path in the same window carries an `offset`, whether it succeeded or failed.
- `covered_after`: the union of `[startLine, startLine + numLines - 1]` over the call itself and that window's later successful reads of the path covers every line of the file. The union is computed over intervals. A read whose structured fields are missing adds no interval, and a result flagged `truncatedByTokenCap` whose range reaches the file's last line adds none either, because the flag says the result stopped before the end of the file. A call whose file size is unknown is never covered.
- `neither`: no later offset read, and not covered by later reads. It is an upper bound on the calls after which the reviewer made no further attempt to read on. The command sees `Read` calls only, so a recovery by Grep, Bash or a diff read is not seen, and its call counts here.

All three print for `code/other`, for prose and for diff handoffs.

**Read share of reviewer spend.** The reviewer windows' summed read weight over successful reads (whole-file and targeted), divided by those windows' own billed weight, both in `read-cost`'s unit. It is a share of modeled billed weight, not of tokens. Parts of the read weight print as shares of it: weight on files over 1,000 lines, that weight for `code/other` reviewed files alone, the diff-handoff part, and the unknown-size part. The raw sums print with the shares.

**Unit.** The same as `read-cost`'s: cache-read-token equivalents with one price ratio across all models, so every share is a share of token equivalents, not of dollars. The report prints the same unit caption.

**Rates and markers.** Every rate prints with its numerator and denominator.
- A zero denominator prints `no data (0/0)`, never `0.0%`.
- A count denominator below 10 prints `insufficient (n/d)`.
- A share of billed or read weight takes the same floor of 10 on the number of reviewer windows behind it, and prints the two weights as its numerator and denominator.

The floor is this command's own constant, separate from `reviewer-yield`'s.

**By reviewer type.** Counts only, for each tracked reviewer type and a total: windows (every reviewer window of the type), and partial, refused and larger-than-one-call calls over reviewed files, diff handoffs not included. The total therefore equals the pooled headline counts, not the sums of the outcome tables. Rates and weights print pooled. A type this repository's `agents/` directory does not track folds into one `(withheld — untracked agent type)` row (see `docs/transcript-analysis-activity.md` § "subagent-mix" for the built-ins-alone fallback).

**Main-thread round Reads.** Per review skill, counts with no rate: the round windows that opened in the window, the `Read` calls inside them (whole-file and targeted), the whole-file reviewed-file calls by outcome class and by size bucket, and the whole-file diff-handoff calls. A call with no result record in the main-thread window has no outcome class. A round window whose opening record has no parsable timestamp is not selected by the window and is counted under Diagnostics.

**Reviewer-yield.** A capture must check the report for the `reviewer-yield pass: not completed` line, because the exit status stays 0 when the pass fails. `reviewer-yield`'s dispatch accumulation runs over a second, subagent-inclusive pass of the same scope, with the window's start and the next day's 00:00:00Z as its bounds. The pass prints dispatches, verdict mix, findings, and cited, active and edited counts, with the same withheld fold. Its figures differ from the read figures in these ways:
- As in `reviewer-yield`, `--until` does not bound the cited, active and edited counts, and the report says so.
- The yield figures hold main-thread and `review-orchestrator`-run dispatches, and a reviewer nested under any other subagent appears in the read figures only.
- The pass line also prints `orchestrator_transcripts_read`, `orchestrator_transcript_read_errors` and `orchestrator_reviewer_dispatches_unresolved`, the three counts of `reviewer-yield`'s coverage line.
- The pass keeps its own skipped-input total, and the section prints it on its own line, apart from the `skipped input:` line.
- The section prints a `skill-fidelity-reviewer` row, because `reviewer-yield` counts that type, although the read figures leave it out.
- The printed `findings` count is bounded: a count above 1,000,000 prints as `over 1,000,000`, so a reviewer's own text cannot set the width of a printed figure.

If `reviewer-yield` or `corpus` raises an `AttributeError`, `TypeError`, `ValueError` or `RecursionError` during the pass, the pass ends and the section prints one fixed line in place of its rows. The line names the four exception classes and no value. A `ValueError` covers an integer over the interpreter's digit limit in a sidecar or a verdict text and a lone surrogate in a hashed path. A `RecursionError` covers JSON nested past the decoder's stack, which the pass can reach through a `.meta.json` sidecar. A transcript line nested past the decoder's stack aborts the run in the shared corpus parser, before the yield pass. Any other exception propagates.

**Malformed records.** Before any scan, each record is reduced, and the reductions below are the whole set.
- A non-object record, or one with a non-string `type`, is dropped.
- A non-object `message` becomes empty, and a non-string `message.id` or `requestId` becomes absent.
- A truthy `usage` that is not an object, or one holding a count too large for a float, becomes an invalid usage, which `read-cost` counts under `invalid_usage_turns` and skips.
- `message.content` that is not a string, null or a list becomes an empty list, a content block's non-string `name` becomes null, and a text block's non-string `text` becomes the empty string.

Those are the fields that `read-cost`'s scan, the request-id deduplication, round detection and their shared text join read. A malformed field outside that set, in a shared module the command calls, can still abort a run, apart from the yield pass above.

**Review-ledger dispositions.** The ledger section opens only the files in `<config-dir>/review-narrative-ledger/` whose name's first slot is the sha256 of one of this checkout's worktree paths, taken as `git worktree list` prints it and as resolved. A point-in-time `lstat` decides by name whether a matching entry is a regular file. A symlink, a named pipe or any other non-regular entry is refused unopened and counts as an unreadable file. The check does not detect a hard link, or a swap of the entry between the check and the open, and the ledger writer's own check has the same limits. One exception: the file listing drops a directory, or a symlink to a directory, without counting it.
- A *disposition row* is an `ADDRESS`, `DEFER` or `SETTLED` row that is not a carry. `CLEAN`, `CONSULT` and `STOP` rows are neither. The report says "disposition row" because the ledger's own *decision* is a narrower set.
- A disposition row is superseded when a later disposition row in the same file, in file order, has an id and names the row's `id` as its `ref`, with an `event_time` before the window's end. A *terminal* row is an unsuperseded disposition row with an id whose `event_time` falls in the window.
- It counts disposition rows, not distinct findings: a finding re-raised in a later round without `--ref` counts again. It prints terminal rows by disposition and the `ADDRESS` and `DEFER` shares of all terminal rows, under the rate rule.
- Each row is reduced on read to `session_id`, `disposition`, `decided_by`, `id`, `ref` and `event_time`. A wrong-typed field, or an `event_time` that is not the writer's `YYYY-MM-DDTHH:MM:SSZ` form, leaves the row out under that field and counts it in `left_out_<field>`, over every row of every date and disposition in the files read. `session_id` comes from the row alone, never from the file name.
- The report also prints id-less disposition rows (superseding nothing, never terminal), unknown dispositions (counted, never printed by value), rows left out by field, the ledger files read, the unreadable ones, whether the ledger directory is present, absent or unreadable, and the sessions with a disposition row in the window and how many of them the transcript scan covered.

**Comparability.** Reviewer windows count by harness version and by model, so a later run can see whether either moved.
- A window's version is the `version` of its first record carrying one. It prints only when it fully matches a bounded shape, ASCII digits joined by dots in two to four parts of one to four digits each, which is a shape and not a vocabulary. Any other value prints as `other`, and a window with no `version` key prints as `unknown`.
- A window's model is its first assistant record's `message.model`. It prints by name only when it is a model `pricing.py` has a base input rate for, a model priced by prompt length included. Any other value prints as `other`, and a window with no assistant record or no `model` key prints as `unknown`. A model unpriced when a baseline was captured prints `other`, and prints by name once `pricing.py`'s table gains it, so compare captures taken with the same pricing table.

**Diagnostics.** The report prints the `skipped input:` line (the same inputs as `read-cost`, for the first pass over the transcripts), and a count of each of these:
- unexplained partials, which are `partial_unflagged` calls on files of 2,000 lines or fewer, since the default line limit cannot explain them, counted over all roles;
- notice agreement, as three counts: `partial_token_cap` calls that no `read_truncation_notice` record names, such records that name neither a `partial_token_cap` call nor a `size_unknown` one, and such records that name a `size_unknown` call. The third count is expected to be nonzero wherever the harness batches several results in one record (`multi_result_record`), so a nonzero value alone is not an instrument defect;
- `size_unknown` calls by reason, over all roles, where `multi_result_record` means one record held several results;
- `other_error` calls over all roles, with their `unrecognised_limit_error` part;
- `skill-fidelity-reviewer` windows left out in the window, reviewer windows with no timestamped record in any window, and review-round windows whose opening record has no parsable timestamp in any window.

**Output invariant.** Every printed figure is an aggregate. No path, session id, project name, ledger id, error text or untracked agent-type name prints, and a model and an agent type print only after a match against a closed set of names, a version only after a match against a bounded shape. Stderr can also carry an API request id through the two request-id notices `pricing.py` prints, as `read-cost`'s stderr does. Stderr is read by the session and is never published.

**Known limits.**
- Both halves of the scope rest on path identity, not repository identity. A live worktree path of this checkout that another repository's checkout occupied earlier, so that checkout's sessions and ledger files match as this repository's, ledger rows appended from this checkout about work elsewhere, a checkout of any repository whose path maps to the same project-directory slug as one of this checkout's worktrees, and a subagent file under an in-scope session, whatever repository the subagent worked in, are not excluded.
- The ledger half reads only this checkout's live worktrees' files. Ledger files of removed worktrees, and of other clones of the repository, are not read. The sample is not a random sample of reviews.
- The transcript half also admits the over-inclusions under `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`": a repo cloned under `<main>/.claude/worktrees/` and a prefix lookalike.
- A transcript older than `cleanupPeriodDays` (default 30 days) is gone, and `review-ledger.sh append` sweeps ledger files idle longer than 30 days, so a window older than that is incomplete.
- `read-cost`'s limits apply to the weights and the turn counts.
- Reviewer windows include plan-review dispatches, whose reads of code files stay in `code/other`, so the per-type rows do not isolate the review skill.
- `covered_after` can be wrong around the last line of a `truncatedByTokenCap` result, in both directions:
  - A flagged result that ends short of the file's last line adds its reported range. Its last reported line can have arrived only in part when the harness cuts by characters. A later read starting after it can then make `covered_after` true for a line never fully read.
  - A flagged result whose range reaches the file's last line adds no interval, although the lines before the last arrived whole. A later read of only the last line then leaves `covered_after` false for a file that was fully read.

  The command sees structured fields only and cannot tell a cut by characters from a cut by lines. It drops the whole range in the second case on purpose, because that under-credits a call and never over-credits one. The reading that a cut by characters delivers the last reported line in part was checked against Claude Code 2.1.318 and 2.1.330 only, and older versions are unverified.
- Ledger shares count disposition rows, so a finding re-raised without `--ref` counts again.

**Publication.** Publishes under `docs/private-project-redaction.md` § "This repository, one account", with the ledger-file scope stated there. Publish only from this repository's own checkout. Cite the command beside any figure. A new figure from it still takes the check in `docs/private-project-redaction.md` § "New figures against the grandfathered set".

**When to reach for it.** Answer "how often did reviewers' whole-file reads of large files come back partial or refused, and how much of reviewer spend went to `Read`", from transcripts and ledgers that are still retained. Run it over a window before and again over a window after any change to how reviewers read files, with the same window length, account and checkout, and compare the figures. A run with `reviewer_windows=0` measured nothing. A run that counts review-round windows and reads no ledger file points at a path-identity miss between this checkout's worktrees and the ledger file names, or at worktrees removed from under `<main>/.claude/worktrees/` (their sessions are scanned but their ledger files are never opened), not at an empty ledger.

---

## author-outcome

**Purpose.** For each `--agent`-typed dispatch (default `code-writer`), did the `code-review` round that judged its diff record a must-fix (`ADDRESS`) finding -- the numerator GitHub issue #800 asks for, so a later measurement can compute what share of `code-writer` dispatches fail their own downstream `/code-review` check. Reads the transcript for round/dispatch structure and the review-narrative-ledger rows each session wrote for disposition; no `gh` calls.

**Flags.**
- `--projects GLOB` / `--this-repo` -- project directory scope (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`"). Each in-scope transcript's own ledger rows are looked up by its session id, so this flag governs the transcript side; the ledger side follows automatically.
- `--agent NAME` -- the `subagent_type` to join dispatches against (default: `code-writer`). The mechanism is not hardcoded to `code-writer`; every other reviewer-agent type is a legal (if less meaningful) value. `inline`, `mixed`, and `unknown` are reserved `authoring_agent` sentinels, not real `subagent_type` values -- passing one exits with an error instead of joining against zero dispatches.
- `--since Nd` -- limit to dispatches with a timestamp in the last N days (e.g. `30d`); default: all time.
  - Compares against the dispatch's own `Agent`/`Task` tool_use record (its *start* position), not its completion -- distinct from the completion index the failure definition below uses for round attribution.
  - Filters which *dispatches* enter "Dispatches in scope" and the reported outcome buckets.
  - Does not filter which rounds are detected or which ledger rows are read -- a round's own signals are evaluated without regard to `--since` at all (see the `authoring_agent inconsistent` counter below for why this distinction matters).

**Ledger lookup.** Ledger files under `<config_dir_root>/review-narrative-ledger/` are branch-keyed (`<repo-hash>.<branch-hash>.jsonl`) or, on a detached HEAD or the default branch, session-keyed (`<repo-hash>.<session-id>.jsonl`). One index per config-dir root reads all of them. It re-lists the directory on every session lookup and re-parses only files whose `(mtime_ns, size)` changed, so a file that appears or grows mid-run is seen and an unchanged file is parsed once. The index skips a line that is not a JSON object, is not UTF-8, or makes the JSON decoder raise past a decode error (an integer over the interpreter's digit limit, or nesting past its stack). It keeps the file's other rows and counts the skip nowhere.

A row belongs to a session when its `session_id` field equals the transcript's own session id (the same id its filename is stem-named after). A row with no `session_id` field belongs to the session named in its own filename. A row whose `session_id` is not a valid session-id component is ignored. A session's rows are concatenated in filename order, then stable-sorted by each row's own `event_time`.

A session with no attributed rows reads as zero rows, and every round in that session falls straight to the marker-write fallback below. A session has none when:

- the session predates `review-ledger.sh`
- every ledger file holding its rows was already swept
- every append for its rounds failed

**Failure definition.** A dispatch's completion index is the position of its paired `tool_result` record, not its `Agent`/`Task` tool_use's own start position. This is because the `code-writer` dispatch being classified can legitimately still be running when a round opens. A round that opened before the dispatch's own output existed cannot have reviewed that output, so only the completion-keyed attribution can be correct. A dispatch's **attributed round** is the `code-review` round with the smallest `open_idx` strictly greater than that completion index. That round's own **round ordinal** is its 1-indexed position in the transcript's own code-review-open sequence for that session. A session's ledger rows that carry an integer `round` (not a JSON boolean) group into **blocks**: each maximal run of one (file, round) pair is one block. The round's **matching rows** are the block at its own rank: the k-th round-open takes the k-th block. Rounds are branch-scoped, so a later session on a branch starts above round 1, and the mapping is by rank rather than by `round` value. A row with no `round` key -- one predating this field -- belongs to no block. A `CONSULT` row, which records a round-cap consult's verdict rather than a review outcome, belongs to no block either, and neither does a `STOP` row, which records a blocking stop's answer.

Each dispatch classifies by walking three tests against its attributed round, in order:

1. No attributed round exists -> **UNRESOLVED**.
2. The round has >=1 matching ledger row with `disposition: ADDRESS` -> **FAILURE**. ADDRESS presence decides this regardless of whether a marker write or another matching row also exists -- the finding was raised against that diff, and a same-round fix does not undo that.
3. Otherwise, the dispatch is a **PASS** iff the round has >=1 matching row (necessarily all `DEFER`/`SETTLED`/`CLEAN`) or a `marker.sh write code-review` Bash call inside its own outcome span; **UNATTRIBUTED** if it has neither.

A round with zero matching ledger rows but a marker-write call is inferred clean rather than treated as a genuine ledger-backed PASS. The cause can be an append that errored, a swept ledger file, or rows that predate round keys, and the data cannot tell them apart. It is counted separately under "rounds with a clean marker write but no round-keyed ledger rows". "Round-number-sequence check" below states which sessions are not classified.

**Truth table for a round's matching rows.** A carry row (`decided_by: carry`) counts by its own disposition.

| Matching rows | Classification | Counted under "rounds classified PASS with at least one SETTLED row" |
|---|---|---|
| `SETTLED` alone, `SETTLED` beside `DEFER` or `CLEAN`, or only `SETTLED` carries | PASS | yes |
| `DEFER` alone, only `DEFER` carries, or `CLEAN` alone | PASS | no |
| Any `ADDRESS` row, an `ADDRESS --ref` that reopens a decision included | FAILURE | no |

The classification rule is unchanged, and an `ADDRESS` row still makes a round a `FAILURE`. The review skill now logs a consult's keep as `SETTLED`, which counts as a PASS, and rows from this schema onward carry a `schema_version` of at least 4. A failure share can therefore step down at the first corpus session holding a `SETTLED` row, because of how the keep is logged and not a change in `code-writer` quality. Re-running the analysis over a window before that row shows no step.

A reopen is a `FAILURE` on purpose, because the engineer now requires the fix. An `ADDRESS --ref` that retracts published text (see the ledger runbook in `docs/scripts.md`'s `review-ledger.sh` entry) also classifies as `FAILURE`. That rare over-count is accepted.

The "rounds classified PASS with at least one SETTLED row" counter counts every classified round in the scanned corpus. It ignores `--since` and the agent type, so it is not a slice of "Dispatches in scope". A consult's keep logged as `ADDRESS` classifies `FAILURE`, and one logged as `SETTLED` classifies `PASS`.

A dispatch whose paired `tool_result` record is absent has no completion index, so it's classified **UNDECIDABLE** before the three-test walk runs. It counts only under Data quality, never in "Dispatches in scope".

Two non-failure buckets, each of which would bias the share if collapsed into PASS:

- **UNRESOLVED** -- no `code-review` round after the dispatch at all (typically the last dispatch of a session). Excluded from the failure-share denominator.
- **UNATTRIBUTED** -- a round ran and left neither a matching ledger row nor a marker write. Excluded from the denominator and reported, so the operator sees the compliance rate rather than absorbing it as a passing grade. A round that raised a genuine `ADDRESS` finding but whose every append failed is indistinguishable from this bucket, since the failed append leaves no row; accepted as narrow, since an append fails only on a script or filesystem error.

**Orchestrator rounds.** A main-thread `review-orchestrator` dispatch is a `code-review` round-open, and the round opens at the dispatch record. The orchestrator runs the review in its own transcript, so author-outcome also reads that one transcript, found through the session's `subagents/*.meta.json` `toolUseId` join, one transcript at a time:

- **Marker fallback.** The fallback also reads whether the orchestrator's own transcript holds a `marker.sh write code-review` call, for each orchestrator spawn inside the round's outcome span. The signal is "attempted, not confirmed": a write counts whether or not it succeeded, on the inline path and the orchestrator path alike. It also counts a command that never ran, in any of these shapes:
  - a short-circuited `false && marker.sh write code-review`;
  - heredoc-body or unbalanced-quote text that tokenizes as an operator followed by the call;
  - any directory's `marker.sh` with trailing arguments.

  A failed, denied or unexecuted marker write therefore reads as PASS in a session with no round-keyed ledger rows. That false-PASS residual can inflate the PASS share, and it affects analytics only.
- **Nested dispatches.** A dispatch of the `--agent` type inside the orchestrator's transcript takes the orchestrator's spawn position as its completion index, so it attributes to the first round-open after the orchestrator's round. Its `--since` check uses its own start timestamp. It is UNDECIDABLE when the orchestrator's transcript holds no `tool_result` for it.
- **Launch-position limitation.** Completion at the spawn position is the same limitation the main thread has, where a dispatch whose `tool_result` is a launch acknowledgement completes at its launch position, and an acknowledgement satisfies the result check. Two residuals follow. A main-thread round that opens while the orchestrator is running is credited with its fix. An orchestrator can return while a nested `code-writer` is still in flight, so the next round is credited with that fix.
- **Unreadable transcripts.** An orchestrator whose transcript is dangling, unreadable or empty, or whose spawn block has no usable `id` (absent, not a string, or empty), contributes no marker and no nested dispatches, and counts under "orchestrator dispatches with no readable transcript records". A non-zero value can explain a rise in the `authoring_agent inconsistent` count, because the unreadable orchestrator's nested `code-writer` is missing and the round's transcript side reads `inline`. The counter also counts dispatches that never ran, which lose no nested `code-writer`, so a non-zero value alone does not establish such a rise.
- **Rounds that end before a ledger append.** Every round-consuming subcommand counts a halted or never-run orchestrator dispatch as a round, whether or not it invoked a review skill. Whether a dispatch one of this repository's gates denied still counts depends on the subcommand; see `docs/transcript-analysis-review-rounds.md` § "review-round-cost", "Round detection caveats". The "Round-number-sequence check" below decides when a round-open with no ledger block makes the session a mismatch. Three cases differ in what author-outcome does with a round that ends early:
  - **Cannot start (it lacks the `Skill` or `Agent` tool), or returns a round-ending `HALT:` before its first ledger append.** The round-open has no ledger block. In a session with no round-keyed ledger rows, the round reads as UNATTRIBUTED and the round-number-mismatch counter does not move. A session flagged by the "Ledger-possibly-swept check" below instead has its dispatches leave the headline under that counter.
  - **Halts after its first ledger append.** The round-open has a ledger block, so the session is no mismatch.
  - **Halts and another round appends a block.** An inline `/code-review` after a round-ending `HALT:` is the designed path. The session holds a round-open with no ledger block and another round-keyed block, so the mismatch rule in the "Round-number-sequence check" below applies.
- **Inherited aborts.** For a session holding an orchestrator spawn, author-outcome reads `subagents/`, so it inherits `corpus._index_subagent_dispatches`' abort on a non-object `*.meta.json`. A non-object line in an orchestrator transcript likewise aborts the run, as it does for the main file.

**Accepted risk: a project-level `cleanupPeriodDays` override is not honored.** `_ledger_sweep_window_days` reads only `$CONFIG_DIR/settings.json` (the global/user-level file), deliberately skipping Claude Code's full settings-precedence resolution. A project-level override that Claude Code's real precedence would honor -- one raising the value above the global default -- is invisible to it, so a session under that project sweeps against the global default instead of its own project's wider window.

**Accepted risk: a deploy-boundary or compaction can mislabel a session's round sequence.** A mid-session deploy boundary or compaction can desynchronize a session's own round-open count from its ledger's `round` sequence in ways the round-number-sequence check below is built to catch. It is bounded by the round-number-mismatch exclusion below, which removes an affected session's dispatches from the headline aggregate entirely rather than leaving them to bias it silently.

**Accepted risk: `authoring_agent` and `disposition` are both self-declared at write time.** `authoring_agent` is checked after the fact by the non-blocking `authoring_agent inconsistent` counter below, so treat it as directional, not verified. `disposition` has no cross-check at all -- a consistently-optimistic self-report (writing `CLEAN`/`DEFER` for a diff that warranted `ADDRESS`) would deflate the failure-share number with no counter to catch it.

**Co-authored rounds.** When several dispatches precede one round, the round's outcome fans out to each -- each contributed bytes to a diff that failed or passed together. The count of such rounds prints as its own Data quality counter. This counter deliberately uses the `--since`-filtered dispatch count, unlike the `authoring_agent inconsistent` counter below, which reads the unfiltered count instead: co-authored measures fan-in to the headline in-scope aggregate, so a dispatch outside the `--since` window shouldn't make an otherwise-single-dispatch round look co-authored.

**Round-number-sequence check.** A session's round-open count and its ledger blocks (see "Failure definition") must map one-to-one by rank. A session counts under "sessions whose ledger round sequence doesn't match the transcript's round-opens" when it has a round-keyed row and either:

- the block count differs from the round-open count -- a gap (a round-open with no ledger row) or a ledger round with no round-open
- the blocks' `round` values are not strictly increasing -- rows recorded out of sequence, a round value reappearing after a different one, or the same round number independently claimed by two different source files (a worktree-subagent race with no safe way to pick one file's row as authoritative), since one round value split across two files necessarily repeats

A session whose ledger rows are entirely legacy (no row carries a `round` key) or that has no rows at all is not evaluated by this check. A session that fails it has every one of its dispatches excluded from the headline outcomes/"Dispatches in scope" numerator-denominator -- the ledger-to-round join for that session can't be trusted, so its dispatches count toward this counter only, never toward FAILURE/PASS/UNRESOLVED/UNATTRIBUTED.

A session is a round-number mismatch when any round-open leaves no ledger block and the session holds another round-keyed block. Another round in the session can supply that block, such as an inline `/code-review` or a retried orchestrator dispatch after a denial. A dispatch one of this repository's gates denied is not a round (see `docs/transcript-analysis-review-rounds.md` § "review-round-cost", "Round detection caveats"). The mismatch leaves every round of the session unclassified, the halted round included, and keeps the session's dispatches out of the headline.

The counter "mismatched sessions with fewer ledger blocks than round-opens" is a subset of the one above, and its unit is sessions too. It records that a mismatched session's blocks fall short, not why. Causes include a round that halts before its append, inline or orchestrator, and consecutive rounds that write the same round value to one ledger file, which `_round_blocks` merges into one block. A stray extra block that makes up for a missing round hides the missing one from both counters (see the first residual below).

A mismatched session's rounds are not classified, and its rows are not read by the counters below. The counters "rounds with a clean marker write but no round-keyed ledger rows" and "authoring_agent inconsistent with the transcript join" therefore skip it. Both read the round-to-row join that the mismatch marks untrusted, and classifying its rounds as row-less would count every marker-write round as having no row, whether or not it had rows. The other counters -- co-authored rounds, undecidable dispatches, malformed dispatch ids, unreadable orchestrator transcripts -- are transcript-side and unchanged.

These residuals remain:

- **A stray block that makes up for a missing round.** If one round's rows are missing and a stray block with a higher round value appears, the count and order still match. The join then misattributes silently.
- **A session that reviews on two branches.** A session whose round values fall when it moves to a second branch (for example round 5, then round 1) is excluded. A round-counter restart following a mid-session worktree switch combined with compaction can be excluded the same way.

A narrower gap also remains: a subagent dispatched into a different worktree under the same session id has its rows attributed by the same `session_id` match, so if this session's own primary rows are missing and the subagent's rows alone happen to form a matching sequence, the check passes even though those rows track the subagent's own review activity rather than rounds this session's own transcript opened.

`review-ledger.sh show`'s stderr header, whose shape `review-ledger.sh --help` states, names the files it read, the row count, and the max round, for an operator debugging a flagged session. In branch scope `show` also reads this worktree's own session file, so its `max_round` can include rows from the default branch (see `docs/scripts.md`'s `review-ledger.sh` entry).

**Ledger-possibly-swept check.** A session counts under "sessions with a code-review round, no attributed ledger row, no opened session-keyed ledger file, and a first round older than the sweep floor" when all of these hold:

- It opened >=1 `code-review` round.
- No ledger rows are attributed to it, and no session-keyed ledger file for it (`*.<session_id>.jsonl`) opened -- a file evicted by a concurrent `clear-stale` sweep between the directory listing and the read counts the same as never having been listed.
- The record at its earliest code-review round's own open position is older than the fixed 30-day `_LEDGER_SWEEP_FLOOR_DAYS` (GH-973). That's the same floor `review-ledger.sh`'s `append` command passes on its dominant eviction path, not `clear-stale`'s dynamically-resolved `cleanupPeriodDays`-driven window. The earliest round's own open, not the session's newest record, is what's compared. A swept file's last successful append is always at or before that round's own open, so keying there never misses a truly-swept file. This also avoids a bias a ledger file's own mtime -- which only advances on `append` -- would otherwise introduce against a transcript's mtime, which advances for the life of the session: a session that reviews early then keeps working past the sweep window would otherwise misread as clean rather than swept. Only that one record's own timestamp is checked, with no fallback to any other record in the session, accepted because Claude Code transcript records reliably carry a `timestamp` field.

This can't tell a swept ledger apart from a session that never landed a row, since both leave the identical no-rows signature. It excludes both alike, exactly as the round-number-mismatch exclusion does for its own untrustworthy-join case. Every dispatch in a flagged session counts toward this counter only, never toward FAILURE/PASS/UNRESOLVED/UNATTRIBUTED. A session with no parseable timestamp on that one record is not evaluated by this check.

**The `authoring_agent inconsistent` counter's own denominator.** Rows with an empty or `unknown` `authoring_agent` are skipped rather than miscounted -- either a pre-migration row, or one that simply never declared the flag. Every other matching row's `authoring_agent` is compared against the transcript-derived determination for that round: whether a `code-writer` dispatch is attributed to the span at all. That comparison deliberately uses an **unfiltered** dispatch count, distinct from the `--since`-filtered count that gates "Dispatches in scope": a round whose authoring dispatch falls just outside a `--since` cutoff still produced its ledger rows without regard to `--since`, so scoping the cross-check to the same filtered count would report every such round as spuriously inconsistent.

This counter is meaningful only when `--agent` is `code-writer` (the default). `review-ledger.sh`'s `--authoring-agent` enum has no case for any other value, so `declared` can never match and the counter fires on nearly every round. Treat that as reduced signal from an unsupported `--agent` value, not a data-quality problem.

**The `dispatches with a missing or empty tool_use_id` counter is corpus-wide, not `--since`-filtered.** A malformed dispatch never reaches the per-dispatch loop where `in_scope` is computed, since `_agent_dispatch_tool_use_ids` drops it from its returned list before that loop ever sees it. Gating it would need a second return channel for a case rare enough -- a well-formed Agent/Task `tool_use` block with a genuinely missing id isn't a shape real transcripts produce -- not to warrant one. The counter also covers a nested dispatch with a missing or empty id inside an orchestrator's transcript.

**The `orchestrator dispatches with no readable transcript records` counter is per spawn and corpus-wide, not `--since`-filtered.** It counts once per orchestrator spawn whose transcript is dangling, unreadable, or readable with no parseable line, even when two spawns share one record, like the malformed-id counter above. It is transcript-side, so a round-number-mismatched session still counts it.

**Sample output.**
```
AUTHOR OUTCOME SOURCES (this repo (N project dirs: L live, U unlisted); 1 root)
agent=code-writer  window=last 30d

Dispatches in scope                                 20
  FAILURE      (round had >=1 ADDRESS)              10
  PASS         (round concluded clean)               6
  UNRESOLVED   (no subsequent round)                 3
  UNATTRIBUTED (round ran, no ledger row, no marker)   1
Failure share: 10 of 16 resolved dispatches (62.5%)

Data quality
  rounds co-authored by >1 dispatch                                                                                                               3
  rounds with a clean marker write but no round-keyed ledger rows                                                                                 0
  sessions whose ledger round sequence doesn't match the transcript's round-opens                                                                 0
  mismatched sessions with fewer ledger blocks than round-opens                                                                                   0
  sessions with a code-review round, no attributed ledger row, no opened session-keyed ledger file, and a first round older than the sweep floor  0
  dispatches with no paired tool_result (undecidable)                                                                                             0
  authoring_agent inconsistent with the transcript join                                                                                           1
  dispatches with a missing or empty tool_use_id                                                                                                  0
  rounds classified PASS with at least one SETTLED row                                                                                            2
  orchestrator dispatches with no readable transcript records                                                                                     0
```

`Failure share` is `FAILURE / (FAILURE + PASS)` -- UNRESOLVED and UNATTRIBUTED are excluded from both the numerator and the denominator, since neither one is evidence the dispatch's diff was reviewed and judged. The aggregate table and Data-quality counters carry no per-project, per-branch, or per-session dimension by construction, so neither has anything for redaction to pseudonymize. The scope header printed above them is a separate case -- see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`" for its `--projects` glob echo caveat.

**Do not publish a failure-share figure computed before the corpus has accumulated.** No historical ledger row carries a `round` field or `authoring_agent` -- the measurement starts only once `review-ledger.sh`'s schema v2 and this subcommand are both live. A number computed over a near-empty numerator is statistically unreliable, not just premature -- wait for the corpus to accumulate before citing a rate. Old (schema v1) ledger rows are never backfilled with a `round` value; they simply never match a round and fall through to the marker-write fallback or UNATTRIBUTED. A round whose `append` calls straddle the schema v2 rollout mid-session can also misclassify as PASS, if a pre-flip `ADDRESS` row lacks a `round` key while a post-flip `DEFER` row in the same round has one -- a one-time artifact bounded by this same sweep window, which is the other reason the accumulation wait matters.

**When to reach for it.** Answer "what share of `code-writer`'s own diffs failed their own downstream review" -- no other subcommand joins the review's own structured disposition back to the dispatch that authored the reviewed diff. `reviewer-yield` classifies a *reviewer's* own verdict shape (findings-found/zero-finding/unclassified), not whether the diff under review passed; `review-round-cost` prices a round's dollars with no pass/fail axis at all.
